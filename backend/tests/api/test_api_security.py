from __future__ import annotations

import logging
import os
import threading
import time
import uuid
from datetime import timedelta

import pytest
from apihelpers import OP, make_settings, make_uploads, start, upload
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.main import create_app
from app.models import Execution, RecipeVersion, Upload, utcnow
from app.services.retention import purge_expired
from app.settings import Settings


# ---- 1. purga con reloj controlado
def _queued(client):
    client.app.state.queue.enqueue = lambda _id: None  # queda 'queued'
    r = start(client, make_uploads(client))
    assert r.status_code == 202
    return r.json()["execution_id"]


def test_purge_stale_running_frees_quota(client):
    rt = client.app.state.runtime
    ex_id = _queued(client)
    t0 = utcnow()
    with rt.session_factory() as db:
        ex = db.get(Execution, ex_id)
        ex.status, ex.started_at = "running", t0
        db.commit()
    limit = rt.settings.job_timeout_s + 60
    assert purge_expired(rt, now=t0 + timedelta(seconds=limit - 1))["stale_running"] == 0
    assert purge_expired(rt, now=t0 + timedelta(seconds=limit + 1))["stale_running"] == 1
    got = client.get(f"/api/v1/executions/{ex_id}", headers=OP).json()
    assert got["status"] == "failed" and got["issues"][0]["params"]["reason"] == "worker_lost"
    assert purge_expired(rt, now=t0 + timedelta(seconds=limit + 2))["stale_running"] == 0  # idempotente


def test_purge_expired_uploads_and_orphans(client, settings):
    rt = client.app.state.runtime
    ups = make_uploads(client)
    base = settings.storage_dir
    keep = [p for p in (base / "uploads").iterdir()]
    old, fresh = base / "uploads" / f"{uuid.uuid4()}.xlsx", base / "uploads" / f"{uuid.uuid4()}.xlsx.part"
    for f in (old, fresh):
        f.write_bytes(b"x")
    long_ago = time.time() - 10 * 3600
    os.utime(old, (long_ago, long_ago))
    old_tmp = base / "tmp" / "muerto"
    old_tmp.mkdir()
    os.utime(old_tmp, (long_ago, long_ago))
    orphan_art = base / "artifacts" / str(uuid.uuid4())
    orphan_art.mkdir()
    (orphan_art / "report.xlsx").write_bytes(b"x")
    os.utime(orphan_art / "report.xlsx", (long_ago, long_ago))
    c = purge_expired(rt)
    assert c["orphan_files"] == 2 and c["tmp_dirs"] == 1
    assert not old.exists() and fresh.exists() and not old_tmp.exists() and not orphan_art.exists()
    assert all(p.exists() for p in keep)  # los binarios con fila no se tocan
    # vencimiento por reloj
    c = purge_expired(rt, now=utcnow() + timedelta(hours=rt.settings.upload_ttl_hours + 1))
    assert c["uploads"] == 2
    assert client.get(f"/api/v1/uploads/{ups['ventas']}", headers=OP).json()["upload_status"] == "expired"
    assert all(not p.exists() for p in keep)


def test_purge_loop_and_stop(client, monkeypatch):
    import app.workers.purge as purge
    calls = []
    monkeypatch.setattr(purge, "purge_expired", lambda rt: calls.append(1) or {})
    stop = threading.Event()
    t = threading.Thread(target=purge.run_loop, args=(client.app.state.runtime, 0.01, stop))
    t.start()
    time.sleep(0.2)
    stop.set()
    t.join(5)
    assert not t.is_alive() and len(calls) >= 2


def test_purge_cli_single_pass(tmp_path, monkeypatch, capsys):
    from app.runtime import build_runtime, set_default_runtime
    from app.workers import purge
    rt = build_runtime(make_settings(tmp_path))
    from app.db import upgrade_head
    upgrade_head(rt.settings.database_url)
    set_default_runtime(rt)
    try:
        purge.main([])
    finally:
        set_default_runtime(None)
    assert "stale_running" in capsys.readouterr().out


# ---- 2. defaults fail-closed
def test_env_defaults_to_production(monkeypatch):
    monkeypatch.delenv("PIANOFLOW_ENV", raising=False)
    monkeypatch.delenv("PIANOFLOW_DEV_AUTH", raising=False)
    monkeypatch.delenv("PIANOFLOW_JOB_BACKEND", raising=False)
    monkeypatch.setenv("PIANOFLOW_DEV_AUTH", "true")
    with pytest.raises(ValueError):
        Settings()
    monkeypatch.delenv("PIANOFLOW_DEV_AUTH")
    assert Settings(job_backend="rq", redis_url="redis://x").env == "production"


def test_import_does_not_build_app():
    import app.main as m
    assert "app" not in vars(m)


# ---- 3. logs sin mensaje de excepciones
def test_uvicorn_logger_filter_drops_message_and_trace(client, caplog):
    lg = logging.getLogger("uvicorn.error")
    with caplog.at_level(logging.ERROR):
        try:
            raise RuntimeError("MARCADOR_DNI_12345678")
        except RuntimeError:
            lg.exception("Exception in ASGI application MARCADOR_DNI_12345678")
    assert "MARCADOR" not in caplog.text and "Traceback" not in caplog.text
    assert "tipo=RuntimeError" in caplog.text


# ---- 4. sin binarios huérfanos si falla el commit
def test_upload_binary_removed_if_db_fails(client, settings, monkeypatch):
    from app.services import uploads as svc

    def boom(*a, **k):
        raise RuntimeError("db caída")
    monkeypatch.setattr(svc, "audit", boom)
    r = upload(client, "ventas_ok.xlsx", "ventas")
    assert r.status_code == 500
    assert list((settings.storage_dir / "uploads").iterdir()) == []


# ---- 5/6. triggers a nivel DB (SQLite aquí; PostgreSQL en test_api_postgres)
def _published(rt):
    with rt.session_factory() as db:
        return db.scalar(select(RecipeVersion.id).where(RecipeVersion.status == "published"))


@pytest.mark.parametrize("sql", [
    "UPDATE recipe_versions SET definition_sha256='x' WHERE id=:i",
    "UPDATE recipe_versions SET version=99 WHERE id=:i",
    "UPDATE recipe_versions SET status='draft' WHERE id=:i",
    "DELETE FROM recipe_versions WHERE id=:i",
])
def test_db_triggers_protect_recipe_versions(client, sql):
    rt = client.app.state.runtime
    with pytest.raises(DBAPIError, match="RECIPE_VERSION_IMMUTABLE"), rt.engine.begin() as c:
        c.execute(text(sql), {"i": _published(rt)})


def test_retired_cannot_return(client):
    rt = client.app.state.runtime
    i = _published(rt)
    with rt.engine.begin() as c:
        c.execute(text("UPDATE recipe_versions SET status='retired' WHERE id=:i"), {"i": i})
    with pytest.raises(DBAPIError, match="RECIPE_VERSION_IMMUTABLE"), rt.engine.begin() as c:
        c.execute(text("UPDATE recipe_versions SET status='published' WHERE id=:i"), {"i": i})


@pytest.mark.parametrize("sql", ["UPDATE audit_events SET event_type='x'", "DELETE FROM audit_events"])
def test_audit_events_append_only(client, sql):
    rt = client.app.state.runtime
    with pytest.raises(DBAPIError, match="AUDIT_APPEND_ONLY"), rt.engine.begin() as c:
        c.execute(text(sql))


# ---- 7. idempotencia degradada
def test_replay_none_is_controlled(client, monkeypatch):
    ups = make_uploads(client)
    key = str(uuid.uuid4())
    assert start(client, ups, key=key).status_code == 202
    from app.services import executions as svc
    monkeypatch.setattr(svc, "_existing", lambda *a: None)
    r = start(client, ups, key=key)
    assert r.status_code == 409 and r.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"


# ---- 8. docs solo dev/test
def test_docs_only_in_dev_or_test(client, tmp_path):
    assert client.get("/api/openapi.json").status_code == 200
    s = Settings(env="production", job_backend="rq", redis_url="redis://x")
    c = TestClient(create_app(s))  # sin lifespan: no toca DB
    assert c.get("/api/docs").status_code == 404 and c.get("/api/openapi.json").status_code == 404


# ---- 9. cuota de uploads
def test_upload_quota(tmp_path):
    s = make_settings(tmp_path, max_active_uploads_per_user=2)
    with TestClient(create_app(s)) as c:
        assert upload(c, "ventas_ok.xlsx", "ventas").status_code == 201
        assert upload(c, "turnos_ok.xlsx", "turnos").status_code == 201
        r = upload(c, "turnos_ok.xlsx", "turnos")
        assert r.status_code == 429 and r.json()["error"]["code"] == "TOO_MANY_ACTIVE_UPLOADS"
        assert r.headers["Retry-After"]
        assert upload(c, "turnos_ok.xlsx", "turnos", headers={"X-Dev-User": "admin_demo"}).status_code == 201
        with c.app.state.runtime.session_factory() as db:  # los vencidos no cuentan
            for u in db.scalars(select(Upload).where(Upload.owner_user_id != "")):
                u.expires_at = utcnow() - timedelta(seconds=1)
            db.commit()
        assert upload(c, "turnos_ok.xlsx", "turnos").status_code == 201
