"""Muestras del editor: hojas reales, encabezados desplazados y aislamiento de datos."""

from __future__ import annotations

from io import BytesIO

import pytest
from apihelpers import ADMIN, AUDITOR, FIX, OP
from openpyxl import Workbook
from sqlalchemy import func, select

from app.models import Upload

URL = "/api/v1/admin/recipes/inspect-excel"


def workbook_bytes():
    wb = Workbook()
    wb.active.title = "Portada"
    wb.active.append(["Informe de ejemplo"])
    ws = wb.create_sheet("Ventas Noviembre")
    ws.append(["Exportación ficticia"])
    ws.append([])
    ws.append(["Operación", None, "Importe", " documento ", "DOCUMENTO", "Fórmula"])
    ws.append(["000123", None, 1234.5, "99-123", "99123", "=1+1"])
    wb.create_sheet("Catálogo oculto").sheet_state = "hidden"
    data = BytesIO()
    wb.save(data)
    wb.close()
    return data.getvalue()


def inspect(client, *, data=None, content=None, name="muestra.xlsx", headers=OP):
    return client.post(URL, headers=headers, data=data or {},
                       files={"file": (name, workbook_bytes() if content is None else content,
                                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})


@pytest.mark.parametrize("headers", [OP, ADMIN])
def test_lists_real_sheets_without_recipe_or_persistent_upload(client, headers):
    before = set(client.app.state.runtime.settings.storage_dir.rglob("*"))
    response = inspect(client, headers=headers)
    assert response.status_code == 200, response.text
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json()["sheets"] == [
        {"name": "Portada", "index": 0, "hidden": False},
        {"name": "Ventas Noviembre", "index": 1, "hidden": False},
        {"name": "Catálogo oculto", "index": 2, "hidden": True},
    ]
    assert response.json()["columns"] == []
    with client.app.state.runtime.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(Upload)) == 0
    assert set(client.app.state.runtime.settings.storage_dir.rglob("*")) == before


def test_reads_selected_sheet_and_header_row_preserving_ids_and_flagging_ambiguities(client):
    response = inspect(client, data={"sheet": "Ventas Noviembre", "header_row": 3})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["sheet"] == "Ventas Noviembre" and result["header_row"] == 3
    assert result["blank_headers"] == ["B"]
    columns = {c["letter"]: c for c in result["columns"]}
    assert columns["A"]["header"] == "Operación"
    assert columns["A"]["sample"][0] == "000123"
    assert columns["C"]["sample"][0] == "1234.5"
    assert columns["A"]["selectable"] is True
    assert columns["D"]["reason"] == columns["E"]["reason"] == "duplicate"
    assert not columns["D"]["selectable"] and not columns["E"]["selectable"]
    assert all(v == "" for v in columns["F"]["sample"])  # No evalúa la fórmula.
    assert "=1+1" not in response.text


def test_wrong_row_and_empty_row_do_not_invent_headers(client):
    response = inspect(client, data={"sheet": "Ventas Noviembre", "header_row": 2})
    assert response.status_code == 200
    assert response.json()["columns"] == []
    response = inspect(client, data={"sheet": "Ventas Noviembre", "header_row": 1})
    assert [c["header"] for c in response.json()["columns"]] == ["Exportación ficticia"]


def test_authentication_and_author_permission(client):
    assert inspect(client, headers={}).status_code == 401
    assert inspect(client, headers=AUDITOR).status_code == 403


@pytest.mark.parametrize(("data", "code"), [
    ({"sheet": "Inventada", "header_row": 1}, "SHEET_NOT_FOUND"),
    ({"sheet": "Ventas Noviembre", "header_row": 0}, "VALIDATION_ERROR"),
    ({"sheet": "Ventas Noviembre", "header_row": "1.5"}, "VALIDATION_ERROR"),
    ({"sheet": "Ventas Noviembre", "header_row": 200001}, "HEADER_NOT_FOUND"),
])
def test_invalid_sheet_or_header_row(client, data, code):
    response = inspect(client, data=data)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == code


@pytest.mark.parametrize(("name", "code"), [
    ("archivo_no_xlsx.xlsx", "FILE_NOT_XLSX"),
    ("ventas_macro_disfrazado.xlsx", "FILE_HAS_MACROS"),
    ("ventas_macro.xlsm", "FILE_HAS_MACROS"),
    ("ventas_corrupto.xlsx", "FILE_CORRUPT"),
])
def test_reuses_safe_xlsx_checks(client, name, code):
    response = inspect(client, content=(FIX / name).read_bytes(), name=name)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == code


def test_inspection_multipart_uses_upload_limit_instead_of_recipe_json_limit(client):
    # El cuerpo excede 512 KiB pero sigue por debajo del límite de carga: debe llegar al lector.
    response = inspect(client, content=b"[" * 600_000)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "FILE_NOT_XLSX"
    # El límite de carga sigue cortando antes de parsear el multipart.
    response = client.post(URL, headers={**OP, "Content-Length": str(30 * 1024 * 1024)}, content=b"x")
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "FILE_TOO_LARGE"


def test_rejects_headers_beyond_column_limit_instead_of_silently_truncating(client):
    wb = Workbook()
    wb.active.cell(1, 250, "Demasiado lejos")
    data = BytesIO()
    wb.save(data)
    wb.close()
    response = inspect(client, content=data.getvalue(), data={"sheet": "Sheet", "header_row": 1})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "TOO_MANY_COLUMNS"
