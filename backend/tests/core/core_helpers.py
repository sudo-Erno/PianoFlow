"""Helpers: generan .xlsx sintéticos en tmp_path con openpyxl y recetas mínimas."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook

from app import core

REPO = Path(__file__).resolve().parents[3]
EXAMPLES = REPO / "recipes" / "examples"
CTX = core.RunContext(executed_at=datetime(2026, 11, 30, 15, 0, tzinfo=UTC), execution_id="exec-test")


def make_xlsx(path: Path, sheets: dict[str, list[list[Any]]], hidden: tuple[str, ...] = ()) -> Path:
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for ri, r in enumerate(rows, start=1):
            for ci, v in enumerate(r, start=1):
                cell = ws.cell(row=ri, column=ci, value=v)
                if isinstance(v, str) and v.startswith("="):
                    cell.data_type = "s"  # texto literal, no fórmula
        if name in hidden:
            ws.sheet_state = "hidden"
    wb.save(path)
    return path


def col(name: str, type_: str = "string", **kw: Any) -> dict[str, Any]:
    d: dict[str, Any] = {"name": name, "type": type_, "required": True, **kw}
    if type_ == "decimal":
        d.setdefault("scale", 2)
        d.setdefault("decimal_separator", ",")
        d.setdefault("thousands_separator", ".")
    if type_ == "date":
        d.setdefault("date_formats", ["%d/%m/%Y", "%Y-%m-%d"])
    return d


def inp(id_: str, columns: list[dict[str, Any]], sheet: Any = "Hoja", header_row: int = 1, **kw: Any) -> dict:
    return {"id": id_, "label": f"Archivo {id_}", "help": "Ayuda ficticia.", "required": True, "formats": ["xlsx"],
            "sheet": sheet, "header_row": header_row, "columns": columns, **kw}


def recipe_dict(inputs: list[dict], steps: list[dict], out_dataset: str, out_cols: list[str] | None = None,
                rounding: str = "half_up", summary_input: str | None = None, match_step: str | None = None) -> dict:
    return {
        "schema_version": "1.0", "recipe_id": "test_recipe", "version": 1, "display_name": "Receta de prueba",
        "description": "Ficticia.", "sector": "demo_comercial",
        "functional_validation": {"status": "pending", "note": "PENDIENTE_VALIDACIÓN_FUNCIONAL"},
        "numeric": {"rounding": rounding}, "inputs": inputs, "steps": steps,
        "outputs": {"file_basename": "salida_test", "null_label": "Sin dato", "sheets": [
            {"dataset": out_dataset, "sheet_name": "Salida",
             "columns": [{"source": c, "header": c} for c in (out_cols or ["__placeholder__"])]}]},
        "summary": {"processed_input": summary_input or inputs[0]["id"],
                    **({"match_step": match_step} if match_step else {})},
    }


def load_example(name: str) -> dict:
    return json.loads((EXAMPLES / f"{name}.json").read_text(encoding="utf-8"))


def codes(issues) -> list[tuple[str, str]]:
    return [(i.code.value, i.severity.value) for i in issues]


def find(issues, code: str, **params: Any):
    out = [i for i in issues if i.code.value == code and all(i.params.get(k) == v for k, v in params.items())]
    return out
