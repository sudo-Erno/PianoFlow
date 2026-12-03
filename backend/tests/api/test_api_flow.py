from __future__ import annotations

import io
import uuid

import openpyxl
import pytest
from apihelpers import (
    ADMIN,
    AUDITOR,
    FIX,
    OP,
    OTHER,
    make_settings,
    make_uploads,
    start,
    upload,
    wait_terminal,
)
from sqlalchemy import select

from app.models import AuditEvent, Execution


def test_health_and_correlation(client):
    r = client.get("/api/v1/health")
    assert r.json() == {"status": "ok"} and r.headers["X-Correlation-ID"]
    assert client.get("/api/v1/health/ready").status_code == 200


def test_auth_required_and_me(client):
    r = client.get("/api/v1/me")
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHENTICATED"
    assert client.get("/api/v1/me", headers={"X-Dev-User": "fantasma"}).status_code == 401
    me = client.get("/api/v1/me", headers=OP).json()
    assert me["role"] == "operator" and me["sector"]["code"] == "demo_comercial" and me["dev_auth"] is True
    assert me["environment"] == "test"


def test_error_format(client):
    r = client.get("/api/v1/recipes/nope", headers=OP)
    body = r.json()["error"]
    assert r.status_code == 404 and body["code"] == "RECIPE_NOT_FOUND"
    assert body["correlation_id"] == r.headers["X-Correlation-ID"] and isinstance(body["details"], list)
    r = client.get("/api/v1/inexistente", headers=OP)
    assert r.status_code == 404 and "error" in r.json()
    r = client.post("/api/v1/executions", headers=OP, json={"recipe_id": "x"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert "input" not in str(r.json())
    r = client.post("/api/v1/executions", headers={**OP, "Content-Type": "application/json"}, content=b"{no")
    assert r.status_code == 400 and r.json()["error"]["code"] == "BAD_REQUEST"


def test_unexpected_error_hides_trace(settings):
    from fastapi.testclient import TestClient

    from app.main import create_app
    app = create_app(settings)

    @app.get("/boom")
    def boom():
        raise RuntimeError("fila 7 DNI 12345678")

    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.get("/boom")
    assert r.status_code == 500 and r.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "12345678" not in r.text and "Traceback" not in r.text and r.headers["X-Correlation-ID"]


def test_catalog(client):
    items = client.get("/api/v1/recipes", headers=OP).json()["items"]
    assert {"demo_prestamos", "demo_referidos"} <= {i["recipe_id"] for i in items}
    assert all(i["last_execution"] is None for i in items)
    q = client.get("/api/v1/recipes?q=PRESTAMOS", headers=OP).json()["items"]
    assert "demo_prestamos" in [i["recipe_id"] for i in q] and "demo_referidos" not in [i["recipe_id"] for i in q]
    assert client.get("/api/v1/recipes?q=prestámos", headers=OP).json()["items"][0]["recipe_id"] == "demo_prestamos"
    d = client.get("/api/v1/recipes/demo_prestamos", headers=OP).json()
    assert "steps" not in d and d["inputs"][0]["input_id"] == "ventas"
    assert d["inputs"][0]["sheet_hint"] == "Ventas" and d["inputs"][0]["max_size_bytes"] == 20 * 1024 * 1024
    assert d["inputs"][0]["expected_columns"][0] == {"header": "operacion_id", "required": True, "type": "string"}
    assert client.get("/api/v1/recipes/demo_prestamos?version=9", headers=OP).status_code == 404


def test_happy_path(client, settings):
    ups = make_uploads(client)
    r = start(client, ups)
    assert r.status_code == 202 and r.json()["status"] == "queued"
    assert r.headers["Location"].endswith(r.json()["execution_id"])
    ex = wait_terminal(client, r.json()["execution_id"])
    assert ex["status"] in ("succeeded", "succeeded_with_warnings"), ex
    assert ex["summary"]["processed"] is not None and ex["inputs"][0]["input_id"] == "ventas"
    assert ex["inputs"][0]["original_filename"] == "ventas_ok.xlsx" and len(ex["inputs"][0]["sha256"]) == 64
    assert ex["period"] is not None and ex["expires_at"]
    kinds = {a["kind"]: a for a in ex["artifacts"]}
    assert set(kinds) == {"report", "issues"}  # manifest no se expone
    for kind, suffix in (("report", "_reporte.xlsx"), ("issues", "_inconsistencias.xlsx")):
        a = kinds[kind]
        assert a["filename"].startswith("estadisticas_prestamos_demo_") and a["filename"].endswith(suffix)
        d = client.get(f"/api/v1/executions/{ex['execution_id']}/artifacts/{a['artifact_id']}", headers=OP)
        assert d.status_code == 200
        assert d.headers["Cache-Control"] == "no-store" and d.headers["X-Content-Type-Options"] == "nosniff"
        assert a["filename"] in d.headers["Content-Disposition"] and "filename*=UTF-8''" in d.headers["Content-Disposition"]
        wb = openpyxl.load_workbook(io.BytesIO(d.content))
        assert wb.sheetnames
    # historial y catálogo reflejan la ejecución
    lst = client.get("/api/v1/executions?status=" + ex["status"], headers=OP).json()
    assert lst["items"][0]["execution_id"] == ex["execution_id"] and lst["items"][0]["can_download"] is True
    rec = client.get("/api/v1/recipes", headers=OP).json()["items"]
    assert next(i for i in rec if i["recipe_id"] == "demo_prestamos")["last_execution"]["execution_id"] == ex["execution_id"]
    # tmp limpio y auditoría sin nombres de archivo
    assert list((settings.storage_dir / "tmp").iterdir()) == []
    with client.app.state.runtime.session_factory() as db:
        events = db.scalars(select(AuditEvent)).all()
        types = {e.event_type for e in events}
        assert {"upload.created", "execution.created", "execution.status_changed", "artifact.downloaded",
                "recipe_version.seeded"} <= types
        assert "ventas_ok" not in str([e.data for e in events])


def test_failed_run_has_blocking_issue_and_only_issues_artifact(client):
    # ventas_ok vs turnos de otra receta no aplica; usamos upload válido pero borramos el binario
    ups = make_uploads(client)
    with client.app.state.runtime.session_factory() as db:
        from app.models import Upload
        up = db.get(Upload, ups["ventas"])
        client.app.state.runtime.storage.delete(up.storage_key)
    r = start(client, ups)
    ex = wait_terminal(client, r.json()["execution_id"])
    assert ex["status"] == "failed"
    issue = next(i for i in ex["issues"] if i["code"] == "JOB_FAILED")
    assert issue["severity"] == "blocking" and issue["params"]["support_ref"]


def test_unexpected_worker_error(client, monkeypatch):
    import app.workers.tasks as tasks
    monkeypatch.setattr(tasks, "run_recipe", lambda *a, **k: (_ for _ in ()).throw(MemoryError("fila 3 secreto")))
    ex = wait_terminal(client, start(client, make_uploads(client)).json()["execution_id"])
    assert ex["status"] == "failed" and ex["artifacts"] == []
    assert ex["issues"][0]["code"] == "JOB_FAILED" and "secreto" not in str(ex)


@pytest.mark.parametrize("name,input_id,code", [
    ("archivo_no_xlsx.xlsx", "ventas", "FILE_NOT_XLSX"),
    ("ventas_macro.xlsm", "ventas", "FILE_HAS_MACROS"),
    ("ventas_macro_disfrazado.xlsx", "ventas", "FILE_HAS_MACROS"),
    ("ventas_falta_columna.xlsx", "ventas", "MISSING_COLUMNS"),
])
def test_invalid_uploads(client, settings, name, input_id, code):
    r = upload(client, name, input_id)
    assert r.status_code == 201
    v = r.json()["validation"]
    assert v["status"] == "invalid" and code in {i["code"] for i in v["issues"]}
    if code != "MISSING_COLUMNS":  # binario borrado de inmediato
        assert list((settings.storage_dir / "uploads").iterdir()) == []
    # y no se puede ejecutar con él
    ok = upload(client, "turnos_ok.xlsx", "turnos").json()["upload_id"]
    e = start(client, {"ventas": r.json()["upload_id"], "turnos": ok})
    assert e.status_code in (410, 422)
    err = e.json()["error"]
    assert err["code"] in ("UPLOAD_INVALID", "UPLOAD_EXPIRED") and err["details"][0]["field"] == "uploads.ventas"


def test_valid_upload_shape(client):
    r = upload(client, "ventas_ok.xlsx", "ventas")
    b = r.json()
    assert b["validation"]["status"] in ("valid", "valid_with_warnings") and b["validation"]["row_count"] > 0
    assert b["recipe_version"] == 1 and len(b["sha256"]) == 64
    g = client.get(f"/api/v1/uploads/{b['upload_id']}", headers=OP).json()
    assert g["upload_status"] == "active" and g["validation"] == b["validation"]


def test_upload_bad_requests(client):
    assert upload(client, "ventas_ok.xlsx", "inexistente").status_code == 422
    assert upload(client, "ventas_ok.xlsx", "ventas", recipe_id="nope").status_code == 404
    assert upload(client, "ventas_ok.xlsx", "ventas", recipe_version="2").status_code == 404
    assert upload(client, "ventas_ok.xlsx", "ventas", headers={}).status_code == 401
    assert upload(client, "ventas_ok.xlsx", "ventas", headers=AUDITOR).status_code == 403


def test_filename_sanitized(client, settings):
    with open(FIX / "ventas_ok.xlsx", "rb") as f:
        r = client.post("/api/v1/uploads", headers=OP, data={"recipe_id": "demo_prestamos", "input_id": "ventas"},
                        files={"file": ("../../etc/<b>pass wd</b>.xlsx", f, "text/plain")})
    assert r.status_code == 201
    name = r.json()["original_filename"]
    assert "/" not in name and "<" not in name and ".." not in name.replace(".xlsx", "")
    files = [p.name for p in (settings.storage_dir / "uploads").iterdir()]
    assert len(files) == 1 and files[0].endswith(".xlsx") and "pass" not in files[0]


def test_too_large(tmp_path):
    from fastapi.testclient import TestClient

    from app.main import create_app
    s = make_settings(tmp_path, max_upload_mb=1)
    with TestClient(create_app(s)) as c:
        big = io.BytesIO(b"PK" + b"0" * (1024 * 1024 + 10))
        # cuerpo dentro del margen multipart: lo corta el streaming del servicio
        r = c.post("/api/v1/uploads", headers=OP, data={"recipe_id": "demo_prestamos", "input_id": "ventas"},
                   files={"file": ("a.xlsx", big)})
        assert r.status_code == 413 and r.json()["error"]["code"] == "FILE_TOO_LARGE"
        assert list((s.storage_dir / "uploads").iterdir()) == []
        # cuerpo muy superior: cortado por el middleware por Content-Length
        huge = io.BytesIO(b"0" * (3 * 1024 * 1024))
        r = c.post("/api/v1/uploads", headers=OP, data={"recipe_id": "demo_prestamos", "input_id": "ventas"},
                   files={"file": ("a.xlsx", huge)})
        assert r.status_code == 413 and r.json()["error"]["code"] == "FILE_TOO_LARGE"
        assert r.headers["X-Correlation-ID"]


def test_idor_across_sectors(client):
    ups = make_uploads(client)
    ex_id = start(client, ups).json()["execution_id"]
    ex = wait_terminal(client, ex_id)
    art = ex["artifacts"][0]["artifact_id"]
    # receta de otro sector: invisible
    assert client.get("/api/v1/recipes", headers=OTHER).json()["items"] == []
    assert client.get("/api/v1/recipes/demo_prestamos", headers=OTHER).status_code == 404
    assert upload(client, "ventas_ok.xlsx", "ventas", headers=OTHER).status_code == 404
    assert client.get(f"/api/v1/uploads/{ups['ventas']}", headers=OTHER).status_code == 404
    r = client.get(f"/api/v1/executions/{ex_id}", headers=OTHER)
    assert r.status_code == 404 and r.json()["error"]["code"] == "EXECUTION_NOT_FOUND"
    assert client.get(f"/api/v1/executions/{ex_id}/artifacts/{art}", headers=OTHER).status_code == 404
    assert client.get("/api/v1/executions", headers=OTHER).json()["items"] == []
    assert start(client, ups, headers=OTHER).status_code == 404
    # ids mal formados -> 404, no 500
    assert client.get("/api/v1/executions/abc", headers=OP).status_code == 404
    assert client.get(f"/api/v1/executions/{ex_id}/artifacts/zzz", headers=OP).status_code == 404
    assert client.get(f"/api/v1/executions/{ex_id}/artifacts/{uuid.uuid4()}", headers=OP).status_code == 404


def test_same_sector_roles(client):
    ups = make_uploads(client)
    ex_id = start(client, ups).json()["execution_id"]
    ex = wait_terminal(client, ex_id)
    art = ex["artifacts"][0]["artifact_id"]
    # admin y auditor ven la ejecución del sector, pero no el upload ajeno
    assert client.get(f"/api/v1/executions/{ex_id}", headers=AUDITOR).status_code == 200
    assert [i["execution_id"] for i in client.get("/api/v1/executions", headers=ADMIN).json()["items"]] == [ex_id]
    assert client.get(f"/api/v1/uploads/{ups['ventas']}", headers=ADMIN).status_code == 404
    # descarga: auditor no puede (403), admin ajeno tampoco (PENDIENTE)
    assert client.get(f"/api/v1/executions/{ex_id}/artifacts/{art}", headers=AUDITOR).status_code == 403
    assert client.get(f"/api/v1/executions/{ex_id}/artifacts/{art}", headers=ADMIN).status_code == 403
    assert start(client, ups, headers=AUDITOR).status_code == 403


def test_idempotency(client):
    ups = make_uploads(client)
    key = str(uuid.uuid4())
    r1 = start(client, ups, key=key)
    r2 = start(client, ups, key=key)
    assert r1.status_code == 202 and r2.status_code == 200
    assert r1.json()["execution_id"] == r2.json()["execution_id"]
    other = make_uploads(client)
    r3 = start(client, other, key=key)
    assert r3.status_code == 409 and r3.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"
    wait_terminal(client, r1.json()["execution_id"])
    with client.app.state.runtime.session_factory() as db:
        assert len(db.scalars(select(Execution)).all()) == 1


def test_execution_validations(client):
    ups = make_uploads(client)
    r = start(client, {"ventas": ups["ventas"]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "INPUT_MISSING"
    assert r.json()["error"]["details"][0]["field"] == "uploads.turnos"
    r = start(client, {**ups, "extra": ups["ventas"]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    assert start(client, ups, version=2).status_code == 409
    # upload ajeno
    foreign = make_uploads(client, headers=OP)
    sw = {"ventas": foreign["ventas"], "turnos": ups["turnos"]}
    assert start(client, sw, headers=ADMIN).status_code == 404  # admin_demo no es dueño
    # upload cruzado (turnos en ventas)
    r = start(client, {"ventas": ups["turnos"], "turnos": ups["turnos"]})
    assert r.status_code == 404
    # idempotency_key inválida
    r = client.post("/api/v1/executions", headers=OP, json={"recipe_id": "demo_prestamos", "recipe_version": 1,
                                                            "uploads": ups, "idempotency_key": "no-uuid"})
    assert r.status_code == 422


def test_expired_upload(client):
    ups = make_uploads(client)
    with client.app.state.runtime.session_factory() as db:
        from datetime import timedelta

        from app.models import Upload, utcnow
        up = db.get(Upload, ups["turnos"])
        up.expires_at = utcnow() - timedelta(minutes=1)
        db.commit()
    r = start(client, ups)
    assert r.status_code == 410 and r.json()["error"]["details"][0] == {"field": "uploads.turnos", "code": "UPLOAD_EXPIRED"}
    assert client.get(f"/api/v1/uploads/{ups['turnos']}", headers=OP).json()["upload_status"] == "expired"


def test_active_limit_and_queue_unavailable(tmp_path):
    from fastapi.testclient import TestClient

    from app.main import create_app
    s = make_settings(tmp_path, max_active_executions_per_user=1)
    with TestClient(create_app(s)) as c:
        ups = make_uploads(c)
        c.app.state.queue.enqueue = lambda _id: None  # queda 'queued'
        assert start(c, ups).status_code == 202
        r = start(c, ups)
        assert r.status_code == 429 and r.json()["error"]["code"] == "TOO_MANY_ACTIVE_EXECUTIONS"
        assert r.headers["Retry-After"]


def test_queue_unavailable(client):
    def boom(_id):
        raise ConnectionError("redis caído")
    client.app.state.queue.enqueue = boom
    r = start(client, make_uploads(client))
    assert r.status_code == 503 and r.json()["error"]["code"] == "QUEUE_UNAVAILABLE"
    last = client.get("/api/v1/executions", headers=OP).json()["items"][0]
    ex = client.get(f"/api/v1/executions/{last['execution_id']}", headers=OP).json()
    assert ex["status"] == "failed" and ex["issues"][0]["params"]["reason"] == "queue_unavailable"


def test_expiration_lazy(client):
    ups = make_uploads(client)
    ex_id = start(client, ups).json()["execution_id"]
    ex = wait_terminal(client, ex_id)
    art = ex["artifacts"][0]["artifact_id"]
    with client.app.state.runtime.session_factory() as db:
        from datetime import timedelta

        from app.models import utcnow
        e = db.get(Execution, ex_id)
        e.expires_at = utcnow() - timedelta(minutes=1)
        db.commit()
    got = client.get(f"/api/v1/executions/{ex_id}", headers=OP).json()
    assert got["status"] == "expired" and got["artifacts"] == [] and any(i["code"] == "EXECUTION_EXPIRED" for i in got["issues"])
    assert got["summary"] is not None
    assert client.get(f"/api/v1/executions/{ex_id}/artifacts/{art}", headers=OP).status_code == 410
    assert list((client.app.state.runtime.settings.storage_dir / "artifacts").glob("*/*")) == []


def test_pagination(client):
    ups = make_uploads(client)
    ids = []
    for _ in range(3):
        r = start(client, ups)
        assert r.status_code == 202, r.text
        ids.append(r.json()["execution_id"])
        wait_terminal(client, ids[-1])
    p1 = client.get("/api/v1/executions?page_size=2", headers=OP).json()
    assert len(p1["items"]) == 2 and p1["next_cursor"]
    p2 = client.get(f"/api/v1/executions?page_size=2&cursor={p1['next_cursor']}", headers=OP).json()
    assert len(p2["items"]) == 1 and p2["next_cursor"] is None
    assert {i["execution_id"] for i in p1["items"] + p2["items"]} == set(ids)
    assert client.get("/api/v1/executions?cursor=basura", headers=OP).status_code == 400
    assert client.get("/api/v1/executions?status=raro", headers=OP).status_code == 422
