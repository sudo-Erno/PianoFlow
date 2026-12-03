"""demo_consolidado: apilado de varios archivos (InputSpec.multiple), cruces encadenados y metricas por join.

Esperados calculados a mano en fixtures/synthetic/generate.py (bloque demo_consolidado), sin usar el motor.
Se omite (skip) mientras el motor o la receta no expongan la feature (ADR-0015).
"""
from __future__ import annotations

from decimal import Decimal

import pytest
from conftest import FIXTURES, RECIPES, _val, artifact, core, load_json, read_sheet

D = FIXTURES / "demo_consolidado"
RECIPE_FILE = RECIPES / "demo_consolidado.json"
CASES = load_json(D / "cases.json")
EXP = load_json(D / "expected_consolidado.json")
RES_SHEET, DET_SHEET = "Resumen por región", "Detalle de operaciones"
NULL = "Sin dato"

try:
    from app.core.recipes.schema import InputSpec

    _HAS_MULTIPLE = "multiple" in InputSpec.model_fields
except Exception:  # pragma: no cover
    _HAS_MULTIPLE = False

pytestmark = pytest.mark.skipif(
    not (RECIPE_FILE.exists() and _HAS_MULTIPLE),
    reason="PENDIENTE: falta recipes/examples/demo_consolidado.json o InputSpec.multiple (ADR-0015)",
)


@pytest.fixture(scope="module")
def recipe():
    return core.load_recipe(load_json(RECIPE_FILE))


def paths(case) -> dict:
    out = {}
    for k, v in case["inputs"].items():
        out[k] = [D / x for x in v] if isinstance(v, list) else D / v
    return out


def run(recipe, case, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    return core.run_recipe(recipe, paths(case), out), out


def _cell(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return Decimal(repr(v))
    if hasattr(v, "date") and callable(v.date):
        return v.date().isoformat()
    return v


def sheet_rows(res, name):
    rows, _ = read_sheet(artifact(res, "report"), name)
    return rows[0], [[_cell(c) for c in r] for r in rows[1:]]


def all_issues(rep):
    """Issues de la validacion global + los de cada entrada (la forma exacta la define el motor)."""
    out = list(getattr(rep, "issues", []))
    files = getattr(rep, "files", None)
    if files:
        for f in files.values():
            out += list(f.issues)
    return out


def issues_of(x):
    return all_issues(x) if hasattr(x, "files") else list(x.issues)


def _find_issue(issues, exp):
    for a in issues:
        if str(_val(a.code)) == exp["code"] and str(_val(a.severity)) == exp["severity"] and all(
            getattr(a, f) == exp[f] for f in ("input_id", "step_id") if f in exp
        ):
            return a
    return None


def join_stats(res, step_id):
    j = res.metrics.joins
    if isinstance(j, dict):
        return j[step_id]
    return next(x for x in j if x.step_id == step_id)


def _g(o, *names):
    for n in names:
        if hasattr(o, n):
            return getattr(o, n)
    raise AttributeError(names)


def assert_join(res, step_id, exp):
    s = join_stats(res, step_id)
    got = {
        "left_rows": _g(s, "left_rows"),
        "matched": _g(s, "matched", "matched_left_rows"),
        "unmatched_left": _g(s, "unmatched_left", "unmatched_left_rows"),
    }
    if "unmatched_right" in exp:
        got["unmatched_right"] = _g(s, "unmatched_right", "unmatched_right_rows")
    assert got == exp, (step_id, got, exp)


def _norm_resumen(rows):
    return sorted(
        (NULL if r[0] is None else r[0], NULL if r[1] is None else r[1], r[2], Decimal(r[3])) for r in rows
    )


def _want_resumen(rows):
    return _norm_resumen([[r[0], r[1], r[2], r[3]] for r in rows])


def _got_resumen(rows):
    return _norm_resumen([[r[0], r[1], r[2], r[3]] for r in rows])


def _want_detalle(rows):
    return [[r[0], r[1], r[2], NULL if r[3] is None else r[3], NULL if r[4] is None else r[4], Decimal(r[5]), r[6]] for r in rows]


def _got_detalle(rows):
    return [[r[0], r[1], r[2], NULL if r[3] is None else r[3], NULL if r[4] is None else r[4],
             r[5], str(r[6]) if r[6] is not None else None] for r in rows]


# --------------------------------------------------------------------------- caso ok
def test_ok_report_equals_hand_computed(recipe, tmp_path):
    res, _ = run(recipe, CASES["ok"], tmp_path)
    assert _val(res.status) == "succeeded_with_warnings"
    h, res_rows = sheet_rows(res, RES_SHEET)
    assert len(h) == 4
    assert _got_resumen(res_rows) == _want_resumen(EXP["sheets"][RES_SHEET]["rows"])
    h, det = sheet_rows(res, DET_SHEET)
    assert len(h) == 7
    got = _got_detalle(det)
    want = _want_detalle(EXP["sheets"][DET_SHEET]["rows"])
    assert got == want  # igualdad exacta (incluye orden por operacion_id y archivo_origen)
    assert sum(r[5] for r in got) == Decimal(EXP["totals"]["importe_total"])
    assert sum(r[2] for r in res_rows) == EXP["totals"]["operaciones"]


def test_no_row_disappears(recipe, tmp_path):
    """Invariante: filas de las 3 partes == filas del detalle == suma de cantidades del resumen."""
    from openpyxl import load_workbook

    n_parts = 0
    for p in CASES["ok"]["inputs"]["ventas"]:
        ws = load_workbook(D / p, read_only=True)["Ventas"]
        n_parts += sum(1 for _ in ws.iter_rows(min_row=2, values_only=True) if any(c is not None for c in _))
    assert n_parts == 15
    res, _ = run(recipe, CASES["ok"], tmp_path)
    _, det = sheet_rows(res, DET_SHEET)
    _, rs = sheet_rows(res, RES_SHEET)
    assert len(det) == n_parts == sum(r[2] for r in rs)
    assert len({r[0] for r in det}) == n_parts  # sin duplicados ni perdidas por operacion


def test_ok_join_metrics(recipe, tmp_path):
    res, _ = run(recipe, CASES["ok"], tmp_path)
    for step, exp in CASES["ok"]["run"]["joins"].items():
        assert_join(res, step, exp)
    h = res.metrics.headline
    assert h.processed == 15
    assert any(i.step_id == "rel_sucursales" for i in res.issues)


def test_ok_issues(recipe, tmp_path):
    res, _ = run(recipe, CASES["ok"], tmp_path)
    for exp in CASES["ok"]["run"]["issues"]:
        a = _find_issue(res.issues, exp)
        assert a is not None, (exp, [(str(_val(i.code)), str(_val(i.severity)), i.step_id, i.count, i.params) for i in res.issues])
        assert a.count == exp["count"] and a.params.get("side") == "left"
    assert not any(_val(i.severity) == "blocking" for i in res.issues)


def test_validate_ok_row_count_total(recipe):
    rep = core.validate_inputs(recipe, paths(CASES["ok"]))
    assert _val(rep.status) in ("valid", "valid_with_warnings")
    assert rep.files["ventas"].row_count == 15


def test_normalization_and_missing_region(recipe, tmp_path):
    res, _ = run(recipe, CASES["ok"], tmp_path)
    _, det = sheet_rows(res, DET_SHEET)
    by_op = {r[0]: r for r in det}
    assert by_op["OP-100003"][2] == "SUCURSAL DEMO B" and by_op["OP-100003"][3] == "Sur"
    assert by_op["OP-200003"][2] == "SUCURSAL DEMO Z" and by_op["OP-200003"][3] in (None, NULL)  # sin region != sin problema


# --------------------------------------------------------------------------- orden de carga / un archivo
@pytest.mark.parametrize("case,key", [("orden_de_carga_invertido", "3,1,2"), ("un_solo_archivo", "1")])
def test_archivo_origen_follows_load_order(recipe, tmp_path, case, key):
    res, _ = run(recipe, CASES[case], tmp_path)
    assert _val(res.status) == CASES[case]["run"]["status"]
    _, det = sheet_rows(res, DET_SHEET)
    assert _got_detalle(det) == _want_detalle(EXP["detalle_by_order"][key])
    assert res.metrics.headline.processed == CASES[case]["run"]["processed"]


def test_single_file_join_metrics(recipe, tmp_path):
    res, _ = run(recipe, CASES["un_solo_archivo"], tmp_path)
    for step, exp in CASES["un_solo_archivo"]["run"]["joins"].items():
        assert_join(res, step, exp)


def test_reordered_load_same_totals(recipe, tmp_path):
    for n in ("a", "b"):
        (tmp_path / n).mkdir()
    a, _ = run(recipe, CASES["ok"], tmp_path / "a")
    b, _ = run(recipe, CASES["orden_de_carga_invertido"], tmp_path / "b")
    _, ra = sheet_rows(a, RES_SHEET)
    _, rb = sheet_rows(b, RES_SHEET)
    assert _got_resumen(ra) == _got_resumen(rb)


# --------------------------------------------------------------------------- adversarios
def test_sucursales_duplicadas(recipe, tmp_path):
    case = CASES["sucursales_duplicadas"]
    res, _ = run(recipe, case, tmp_path)
    assert _val(res.status) == "succeeded_with_warnings"
    dup = _find_issue(res.issues, case["run"]["issues"][0])
    assert dup is not None
    _, rs = sheet_rows(res, RES_SHEET)
    assert _got_resumen(rs) == _want_resumen(case["run"]["resumen"])  # filas de B sin region (politica report)
    _, det = sheet_rows(res, DET_SHEET)
    assert len(det) == 15  # ninguna fila desaparece
    assert {r[3] for r in det if r[2] == "SUCURSAL DEMO B"} <= {None, NULL}
    assert_join(res, "rel_sucursales", case["run"]["joins"]["rel_sucursales"])
    s = join_stats(res, "rel_sucursales")
    assert (_g(s, "duplicates_excluded", "duplicate_key_rows")) >= 1


def test_estructura_distinta_blocks_whole_input(recipe, tmp_path):
    case = CASES["estructura_distinta"]
    rep = core.validate_inputs(recipe, paths(case))
    assert _val(rep.status) == "invalid"
    a = _find_issue(all_issues(rep), case["validate"]["ventas"]["issues"][0])
    assert a is not None, all_issues(rep)
    assert a.file_index == 2  # el archivo que no coincide es el 2 en orden de carga
    res, out = run(recipe, case, tmp_path)
    assert _val(res.status) == "failed"
    assert artifact(res, "report") is None and not (out / "report.xlsx").exists()
    assert any(_val(i.severity) == "blocking" for i in res.issues)


def test_demasiados_archivos(recipe, tmp_path):
    case = CASES["demasiados_archivos"]
    rep = core.validate_inputs(recipe, paths(case))
    assert _val(rep.status) == "invalid"
    assert _find_issue(all_issues(rep), case["validate"]["ventas"]["issues"][0]) is not None, all_issues(rep)
    res, out = run(recipe, case, tmp_path)
    assert _val(res.status) == "failed"
    assert artifact(res, "report") is None
    assert any(str(_val(i.code)) == "TOO_MANY_FILES" for i in res.issues)


def test_missing_ventas_blocks(recipe, tmp_path):
    out = tmp_path / "o"
    out.mkdir()
    p = paths(CASES["ok"])
    del p["ventas"]
    res = core.run_recipe(recipe, p, out)
    assert _val(res.status) == "failed" and artifact(res, "report") is None


def test_no_pii_in_issue_params(recipe, tmp_path):
    res, _ = run(recipe, CASES["sucursales_duplicadas"], tmp_path)
    for i in res.issues:
        s = str(i.params)
        assert "OP-" not in s and "Sucursal" not in s and "Sur" not in s.split()
