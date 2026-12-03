"""Fixtures compartidos de aceptacion. Solo usa la API publica de app.core (docs/architecture.md §4)."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[2]
REPO = BACKEND.parent
FIXTURES = REPO / "fixtures" / "synthetic"
RECIPES = REPO / "recipes" / "examples"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

try:
    import app.core as core
    _ENGINE_READY = all(hasattr(core, n) for n in ("load_recipe", "validate_input", "validate_inputs", "run_recipe"))
except ImportError:  # motor aun no disponible
    core = None
    _ENGINE_READY = False

if not _ENGINE_READY:
    # No se puede ejecutar nada sin motor: se ignora la coleccion (se informa en la cabecera de pytest).
    collect_ignore_glob = ["test_*.py"]


def pytest_report_header(config):
    return None if _ENGINE_READY else "ACEPTACION OMITIDA: app.core no exporta aun load_recipe/validate_input(s)/run_recipe"


# El motor puede emitir codigos distintos para el mismo hecho segun spec (recipe-spec §8)
# o ADR-0013 (FILE_CORRUPT / FILE_HAS_MACROS). Se aceptan ambos y se reporta la discrepancia.
CODE_ALIASES: dict[str, set[str]] = {}  # códigos canónicos según ADR-0013; sin alias


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def recipes():
    out = {}
    for rid in ("demo_prestamos", "demo_referidos"):
        files = sorted(RECIPES.glob(f"{rid}*.json"))
        assert files, f"falta recipes/examples/{rid}*.json"
        out[rid] = core.load_recipe(load_json(files[-1]))
    return out


def case_inputs(recipe_id: str, case: dict) -> dict[str, Path]:
    return {k: FIXTURES / recipe_id / v for k, v in case["inputs"].items()}


def _val(x):
    return getattr(x, "value", x)


def issue_matches(actual, exp: dict) -> bool:
    codes = CODE_ALIASES.get(exp["code"], {exp["code"]})
    got = str(_val(actual.code))
    alt = set(exp.get("alt_codes", []))
    if got not in codes | alt:
        return False
    if got in alt:  # codigo alternativo documentado: se valida severidad/columna, no params de otro codigo
        return str(_val(actual.severity)) == exp["severity"] and actual.column in (None, exp.get("column"))
    if str(_val(actual.severity)) != exp["severity"]:
        return False
    for f in ("input_id", "step_id", "column"):
        if f in exp and getattr(actual, f) != exp[f]:
            return False
    if "count" in exp and actual.count != exp["count"]:
        return False
    return all(actual.params.get(k) == v for k, v in exp.get("params", {}).items())


def assert_issues(actual_issues, expected_issues, where=""):
    for exp in expected_issues:
        assert any(issue_matches(a, exp) for a in actual_issues), (
            f"{where}: no se encontro issue esperado {exp}; "
            f"reales={[(str(_val(a.code)), str(_val(a.severity)), a.input_id, a.step_id, a.column, a.count, a.params) for a in actual_issues]}"
        )


def artifact(result, kind: str) -> Path | None:
    for a in result.artifacts:
        if str(_val(a.kind)) == kind:
            return Path(a.path)
    return None


def read_sheet(path: Path, name: str):
    from openpyxl import load_workbook

    wb = load_workbook(path, data_only=True)
    ws = wb[name]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    return rows, ws


def run(recipe, rid: str, case: dict, tmp_path: Path, **kw):
    out = tmp_path / "out"
    out.mkdir()
    return core.run_recipe(recipe, case_inputs(rid, case), out, **kw), out
