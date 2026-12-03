"""Contra PostgreSQL real. Se saltea sin PIANOFLOW_TEST_PG_URL (p. ej. postgresql+psycopg://postgres:x@127.0.0.1:55432/postgres)."""

from __future__ import annotations

import os

import pytest
from alembic import command
from apihelpers import OP, make_settings, make_uploads, start, wait_terminal
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db import alembic_config, make_engine
from app.main import create_app

PG = os.environ.get("PIANOFLOW_TEST_PG_URL")
pytestmark = [pytest.mark.postgres, pytest.mark.skipif(not PG, reason="PIANOFLOW_TEST_PG_URL no definida")]


@pytest.fixture
def pg_url():
    eng = make_engine(PG)
    with eng.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE"))
        c.execute(text("CREATE SCHEMA public"))
    eng.dispose()
    return PG


def test_migrations_triggers_and_full_flow(pg_url, tmp_path):
    cfg = alembic_config(pg_url)
    command.upgrade(cfg, "head")
    s = make_settings(tmp_path, database_url=pg_url)
    with TestClient(create_app(s)) as c:
        ex = wait_terminal(c, start(c, make_uploads(c)).json()["execution_id"])
        assert ex["status"] in ("succeeded", "succeeded_with_warnings") and len(ex["artifacts"]) == 2
        assert c.get("/api/v1/health/ready").status_code == 200
        rt = c.app.state.runtime
        with rt.engine.connect() as conn:
            rid = conn.execute(text("SELECT id FROM recipe_versions WHERE status='published' LIMIT 1")).scalar()
        for sql in ("UPDATE recipe_versions SET definition='{}'::jsonb WHERE id=:i",
                    "UPDATE recipe_versions SET status='draft' WHERE id=:i",
                    "UPDATE recipe_versions SET version=77 WHERE id=:i",
                    "DELETE FROM recipe_versions WHERE id=:i"):
            with pytest.raises(DBAPIError, match="RECIPE_VERSION_IMMUTABLE"), rt.engine.begin() as conn:
                conn.execute(text(sql), {"i": rid})
        for sql in ("UPDATE audit_events SET event_type='x'", "DELETE FROM audit_events", "TRUNCATE audit_events"):
            with pytest.raises(DBAPIError, match="AUDIT_APPEND_ONLY"), rt.engine.begin() as conn:
                conn.execute(text(sql))
        assert c.get("/api/v1/me", headers=OP).status_code == 200
    command.downgrade(cfg, "base")
