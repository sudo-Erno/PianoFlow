from __future__ import annotations

import json
import shutil
import uuid

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from apihelpers import OP, RECIPES, make_settings, make_uploads, start, wait_terminal
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError

from app.db import alembic_config, make_engine
from app.main import create_app
from app.models import Base, Execution, ImmutableRecipeVersionError, RecipeVersion
from app.settings import Settings


def test_dev_auth_blocked_outside_development():
    for env in ("production", "staging"):
        with pytest.raises(ValueError):
            Settings(env=env, dev_auth=True, job_backend="rq", redis_url="redis://x")
    Settings(env="development", dev_auth=True)
    Settings(env="test", dev_auth=True)
    assert Settings(env="production", job_backend="rq", redis_url="redis://x").dev_auth is False


def test_dev_auth_env_vars(monkeypatch):
    monkeypatch.setenv("PIANOFLOW_ENV", "production")
    monkeypatch.setenv("PIANOFLOW_DEV_AUTH", "true")
    with pytest.raises(ValueError):
        Settings()
    monkeypatch.setenv("PIANOFLOW_ENV", "development")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///x.db")
    monkeypatch.setenv("REDIS_URL", "redis://r:6379/0")
    s = Settings()
    assert s.dev_auth and s.database_url == "sqlite:///x.db" and s.redis_url == "redis://r:6379/0"


def test_other_unsafe_settings():
    with pytest.raises(ValueError):
        Settings(env="production", job_backend="thread")
    with pytest.raises(ValueError):
        Settings(job_backend="rq")


def test_no_auth_mechanism_when_dev_auth_off(tmp_path):
    with TestClient(create_app(make_settings(tmp_path, dev_auth=False))) as c:
        assert c.get("/api/v1/me", headers=OP).status_code == 401


def test_migration_up_down_and_matches_models(tmp_path):
    url = f"sqlite:///{tmp_path}/m.db"
    cfg = alembic_config(url)
    command.upgrade(cfg, "head")
    eng = make_engine(url)
    names = set(inspect(eng).get_table_names())
    assert {"sectors", "users", "recipes", "recipe_versions", "uploads", "executions", "execution_inputs",
            "artifacts", "audit_events"} <= names
    with eng.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": False}), Base.metadata)
    assert diff == []
    eng.dispose()
    command.downgrade(cfg, "base")
    eng = make_engine(url)
    assert set(inspect(eng).get_table_names()) <= {"alembic_version"}
    eng.dispose()


def test_seed_idempotent_and_immutable(tmp_path, client):
    rt = client.app.state.runtime
    with rt.session_factory() as db:
        rvs = db.scalars(select(RecipeVersion)).all()
        assert len(rvs) == len(list(RECIPES.glob("*.json"))) and all(r.status == "published" and r.source == "seed" for r in rvs)
        rv = rvs[0]
        rv.definition = {**rv.definition, "description": "cambiada"}
        with pytest.raises(ImmutableRecipeVersionError):
            db.commit()
        db.rollback()
    # reiniciar con el mismo contenido: sin duplicados
    with TestClient(create_app(client.app.state.runtime.settings)) as c2:
        assert len(c2.get("/api/v1/recipes", headers=OP).json()["items"]) == len(list(RECIPES.glob("*.json")))
    # mismo version, JSON distinto -> el arranque falla
    d = tmp_path / "recipes"
    shutil.copytree(RECIPES, d)
    p = d / "demo_prestamos.json"
    data = json.loads(p.read_text())
    data["description"] = "Otra descripción"
    p.write_text(json.dumps(data))
    s = make_settings(tmp_path, recipes_dir=d)
    with pytest.raises(Exception, match="RECIPE_VERSION_IMMUTABLE"), TestClient(create_app(s)):
        pass


def test_new_version_retires_previous(tmp_path, client):
    d = tmp_path / "recipes"
    shutil.copytree(RECIPES, d)
    p = d / "demo_prestamos.json"
    data = json.loads(p.read_text())
    data["version"] = 2
    p.write_text(json.dumps(data))
    s = make_settings(tmp_path, recipes_dir=d)
    with TestClient(create_app(s)) as c:
        assert c.get("/api/v1/recipes/demo_prestamos", headers=OP).json()["version"] == 2
        ups = make_uploads(c)  # quedan en v2
        assert start(c, ups, version=1).status_code == 409
        with c.app.state.runtime.session_factory() as db:
            st = {r.version: r.status for r in db.scalars(select(RecipeVersion)) if r.definition["recipe_id"] == "demo_prestamos"}
        assert st == {1: "retired", 2: "published"}


def test_unique_idempotency_constraint(client):
    ups = make_uploads(client)
    ex_id = start(client, ups).json()["execution_id"]
    wait_terminal(client, ex_id)
    with client.app.state.runtime.session_factory() as db:
        ex = db.get(Execution, ex_id)
        dup = Execution(recipe_version_id=ex.recipe_version_id, owner_user_id=ex.owner_user_id, sector_id=ex.sector_id,
                        status="queued", idempotency_key=ex.idempotency_key, request_fingerprint="x")
        db.add(dup)
        with pytest.raises(IntegrityError):
            db.flush()


def test_rq_backend_with_fakeredis(tmp_path):
    import fakeredis
    from rq import SimpleWorker

    from app.runtime import set_default_runtime
    from app.workers.queue import RqJobQueue

    s = make_settings(tmp_path, job_backend="rq", redis_url="redis://fake:6379/0")
    conn = fakeredis.FakeStrictRedis()
    app = create_app(s)
    with TestClient(app) as c:
        rt = c.app.state.runtime
        c.app.state.queue = RqJobQueue(rt, connection=conn)
        assert c.get("/api/v1/health/ready").status_code == 200
        r = start(c, make_uploads(c))
        assert r.status_code == 202
        ex_id = r.json()["execution_id"]
        q = c.app.state.queue.queue
        assert q.name == "default" and q.count == 1
        assert c.get(f"/api/v1/executions/{ex_id}", headers=OP).json()["status"] == "queued"
        set_default_runtime(rt)  # lo que haría `rq worker` desde el entorno
        SimpleWorker([q], connection=conn).work(burst=True)
        ex = c.get(f"/api/v1/executions/{ex_id}", headers=OP).json()
        assert ex["status"] in ("succeeded", "succeeded_with_warnings") and len(ex["artifacts"]) == 2
        assert uuid.UUID(ex["execution_id"])


def test_ready_fails_when_redis_down(tmp_path):
    import fakeredis

    from app.workers.queue import RqJobQueue
    s = make_settings(tmp_path, job_backend="rq", redis_url="redis://fake:6379/0")
    with TestClient(create_app(s)) as c:
        conn = fakeredis.FakeStrictRedis()
        q = RqJobQueue(c.app.state.runtime, connection=conn)
        conn.ping = lambda: (_ for _ in ()).throw(ConnectionError())
        c.app.state.queue = q
        r = c.get("/api/v1/health/ready")
        assert r.status_code == 503 and r.json() == {"status": "unavailable"}
