from __future__ import annotations

import json
import uuid
from datetime import date, timedelta

import pytest
from apihelpers import ADMIN, AUDITOR, FIX, OP, OTHER, RECIPES, make_uploads, start, wait_terminal
from openpyxl import Workbook
from sqlalchemy import func, select

from app.models import Artifact, AuditEvent, Execution, utcnow
from app.services.artifact_preview import read_preview


@pytest.fixture
def executed(client):
    result = start(client, make_uploads(client))
    return wait_terminal(client, result.json()["execution_id"])


def url(ex, kind="report"):
    artifact = next(a for a in ex["artifacts"] if a["kind"] == kind)
    return f"/api/v1/executions/{ex['execution_id']}/artifacts/{artifact['artifact_id']}/preview"


def test_preview_reads_actual_report_formats_and_pages_without_downloading(client, executed):
    response = client.get(url(executed), headers=OP, params={"page_size": 3})
    assert response.status_code == 200, response.text
    assert response.headers["Cache-Control"] == "no-store"
    assert "Content-Disposition" not in response.headers
    result = response.json()
    assert result["sheets"] == ["Resumen por sucursal", "Detalle de operaciones"]
    assert result["columns"] == ["Sucursal", "Canal", "Cantidad de operaciones", "Importe total", "Importe promedio"]
    assert result["rows"] == [
        ["SUCURSAL DEMO A", "PRESENCIAL", "1", "300,00", "300,00"],
        ["SUCURSAL DEMO A", "TELEFONICO", "1", "100,10", "100,10"],
        ["SUCURSAL DEMO A", "WEB", "2", "3.500,77", "1.750,39"],
    ]
    assert result["offset"] == 0 and result["has_more"]
    response = client.get(url(executed), headers=OP, params={"page_size": 3, "offset": 3})
    assert response.json()["rows"][0] == ["SUCURSAL DEMO B", "PRESENCIAL", "1", "10.000,10", "10.000,10"]
    with client.app.state.runtime.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.event_type == "artifact.downloaded")) == 0


def test_switch_sheet_preview_issues_and_end_of_data(client, executed):
    result = client.get(url(executed), headers=OP, params={"sheet": "Detalle de operaciones", "offset": 10, "page_size": 5}).json()
    assert result["sheet"] == "Detalle de operaciones"
    assert len(result["rows"]) == 2 and result["has_more"] is False
    assert client.get(url(executed), headers=OP, params={"sheet": "Detalle de operaciones", "offset": 12}).json()["rows"] == []
    issues = client.get(url(executed, "issues"), headers=OP, params={"sheet": "Observaciones"}).json()
    assert issues["kind"] == "issues"
    assert issues["sheets"] == ["Resumen", "Observaciones", "Detalle"]
    assert "Descripción" in issues["columns"] and len(issues["rows"]) > 0
    invalid = client.get(url(executed), headers=OP, params={"sheet": "Hoja inexistente"})
    assert invalid.status_code == 422 and invalid.json()["error"]["code"] == "SHEET_NOT_FOUND"


@pytest.mark.parametrize("params", [{"offset": -1}, {"offset": 1_000_001}, {"page_size": 0}, {"page_size": 101}, {"sheet": "x" * 101}])
def test_preview_query_limits(client, params):
    response = client.get(f"/api/v1/executions/{uuid.uuid4()}/artifacts/{uuid.uuid4()}/preview", headers=OP, params=params)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_preview_enforces_same_permissions_as_download(client, executed):
    assert client.get(url(executed)).status_code == 401
    assert client.get(url(executed), headers=AUDITOR).status_code == 403
    assert client.get(url(executed), headers=ADMIN).status_code == 403
    assert client.get(url(executed), headers=OTHER).status_code == 404
    other = wait_terminal(client, start(client, make_uploads(client)).json()["execution_id"])
    foreign_artifact = next(a for a in other["artifacts"] if a["kind"] == "report")["artifact_id"]
    response = client.get(f"/api/v1/executions/{executed['execution_id']}/artifacts/{foreign_artifact}/preview", headers=OP)
    assert response.status_code == 404
    assert client.get("/api/v1/executions/invalid/artifacts/invalid/preview", headers=OP).status_code == 404


def test_draft_test_results_can_be_previewed_by_their_author(client):
    definition = json.loads((RECIPES / "demo_prestamos.json").read_text())
    definition["recipe_id"] = "preview_borrador"
    created = client.post("/api/v1/admin/recipes", headers=OP, json={"definition": definition})
    assert created.status_code == 201
    uploads = {}
    for source, filename in (("ventas", "ventas_ok.xlsx"), ("turnos", "turnos_ok.xlsx")):
        with (FIX / filename).open("rb") as file:
            response = client.post("/api/v1/uploads", headers=OP,
                                   data={"recipe_id": "preview_borrador", "recipe_version": 1, "input_id": source, "mode": "test"},
                                   files={"file": (filename, file, "application/octet-stream")})
        assert response.status_code == 201
        uploads[source] = response.json()["upload_id"]
    response = client.post("/api/v1/executions", headers=OP, json={"recipe_id": "preview_borrador", "recipe_version": 1,
        "mode": "test", "uploads": uploads, "idempotency_key": str(uuid.uuid4())})
    result = wait_terminal(client, response.json()["execution_id"])
    assert result["is_test"]
    preview = client.get(url(result), headers=OP)
    assert preview.status_code == 200 and preview.json()["rows"]


def test_expired_preview_cannot_read_deleted_artifacts(client, executed):
    with client.app.state.runtime.session_factory() as db:
        ex = db.get(Execution, executed["execution_id"])
        ex.expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    response = client.get(url(executed), headers=OP)
    assert response.status_code == 410 and response.json()["error"]["code"] == "EXECUTION_EXPIRED"


def test_corrupt_preview_returns_safe_error(client, executed):
    with client.app.state.runtime.session_factory() as db:
        art = db.get(Artifact, executed["artifacts"][0]["artifact_id"])
        client.app.state.runtime.storage.path_for(art.storage_key).write_bytes(b"contenido-ficticio-que-no-se-debe-devolver")
    response = client.get(url(executed), headers=OP)
    assert response.status_code == 422 and response.json()["error"]["code"] == "PREVIEW_UNAVAILABLE"
    assert "contenido-ficticio" not in response.text


def test_preview_displays_ids_dates_percentages_zero_and_empty_cells(tmp_path):
    path = tmp_path / "ejemplo.xlsx"
    wb = Workbook(write_only=False)
    ws = wb.active
    ws.append(["Código", "Fecha", "Porcentaje", "Importe", "Cero", "Vacío", "Texto"])
    ws.append(["000123", date(2026, 12, 3), 0.125, 1234.555, 0, None, "=texto literal"])
    ws["C2"].number_format = "0.00%"
    ws["D2"].number_format = "#,##0.00"
    ws["G2"].data_type = "s"
    wb.save(path)
    wb.close()
    preview = read_preview(path, sheet=None, offset=0, page_size=50)
    assert preview["rows"] == [["000123", "03/12/2026", "12,50 %", "1.234,56", "0", "", "=texto literal"]]
    assert preview["has_more"] is False


def test_preview_empty_sheet_and_explicit_display_limits(tmp_path):
    path = tmp_path / "limites.xlsx"
    wb = Workbook(write_only=True)
    wb.create_sheet("Vacía")
    ws = wb.create_sheet("Larga")
    ws.append([f"Columna {n}" for n in range(201)])
    ws.append(["x" * 600, *range(200)])
    wb.save(path)
    wb.close()
    empty = read_preview(path, sheet="Vacía", offset=0, page_size=50)
    assert empty["rows"] == [] and empty["columns"] == [] and empty["has_more"] is False
    long = read_preview(path, sheet="Larga", offset=0, page_size=50)
    assert len(long["columns"]) == 200 and len(long["rows"][0]) == 200
    assert long["truncated_columns"] and long["truncated_cells"]
    assert long["rows"][0][0] == "x" * 500 + "…"
