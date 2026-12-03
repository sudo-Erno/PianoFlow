"""demo_claves (ADR-0016): claves por par de columnas, compare, step normalize y error de tipos.

Esperados calculados a mano en fixtures/synthetic/generate.py (bloque demo_claves, con selfcheck sin motor).
Las recetas viven en fixtures/synthetic/demo_claves/recipe_*.json (no estan en el catalogo).
"""
from __future__ import annotations

from decimal import Decimal

import pytest
from conftest import FIXTURES, _val, artifact, core, load_json, read_sheet

D = FIXTURES / "demo_claves"
EXP = load_json(D / "expected_claves.json")
INPUTS = {"stock": D / "stock.xlsx", "bajas": D / "bajas.xlsx"}


def _recipe(name):
    return core.load_recipe(load_json(D / f"recipe_{name}.json"))


@pytest.fixture(scope="module", params=["a", "b", "c"])
def case(request, tmp_path_factory):
    key = request.param.upper()
    out = tmp_path_factory.mktemp(f"claves_{key}")
    res = core.run_recipe(_recipe(request.param), INPUTS, out)
    return key, res


def _rows(res):
    rows, _ = read_sheet(artifact(res, "report"), "Detalle")
    return rows[0], rows[1:]


def _norm(v, is_money):
    if v is None:
        return None
    return str(Decimal(repr(v)).quantize(Decimal("0.01"))) if is_money else v


def test_estado_y_cruce(case):
    key, res = case
    exp = EXP[key]
    assert str(_val(res.status)) == "succeeded_with_warnings"
    j = next(x for x in res.metrics.joins if x.step_id == "cruce")
    got = {f: getattr(j, f) for f in exp["join"]}
    assert got == exp["join"]
    # invariante: ninguna fila desaparece
    assert j.output_rows == j.left_rows == 9
    assert res.metrics.headline.processed == 9


def test_reporte_exacto_e_invariante_de_filas(case):
    key, res = case
    exp = EXP[key]
    headers, rows = _rows(res)
    assert headers == exp["headers"]
    imp = headers.index("Importe")
    got = [[_norm(c, i == imp) for i, c in enumerate(r)] for r in rows]
    assert len(got) == len(exp["rows"]) == 9
    for n, (g, w) in enumerate(zip(got, exp["rows"], strict=True)):
        for c, (a, b) in enumerate(zip(g, w, strict=True)):
            if b is None:  # vacio (o vaciado por una limpieza) -> nulo -> null_label (recipe-spec §3.3)
                assert a == "Sin dato", (key, n, headers[c], a)
            else:
                assert a == b, (key, n, headers[c], a, b)
    assert len(got) == 9
    # la clave original queda intacta (con espacios/puntos/guiones), en el mismo orden del archivo
    assert [r[0] for r in rows[:5]] == EXP["stock_cuil_original"][:5]
    # el total de importes se conserva
    assert sum(Decimal(r[imp]) for r in got) == Decimal(EXP["stock_total"])


def _count(issues, code, **want):
    n = 0
    for i in issues:
        if str(_val(i.code)) != code:
            continue
        if all(i.params.get(k) == v for k, v in want.items()):
            n += i.count or 0
    return n


def test_issues_clasificados(case):
    key, res = case
    e = EXP[key]["issues"]
    iss = res.issues
    assert _count(iss, "EMPTY_KEY_VALUES", side="left") == e["EMPTY_KEY_VALUES/left"]
    left = sum((i.count or 0) for i in iss if str(_val(i.code)) == "UNMATCHED_ROWS" and i.params.get("side", "left") == "left")
    assert left == e["UNMATCHED_ROWS/left"]
    assert _count(iss, "UNMATCHED_ROWS", side="right") == e["UNMATCHED_ROWS/right"]
    assert _count(iss, "UNMATCHED_ROWS", reason="duplicate_key") == e["UNMATCHED_ROWS/duplicate_key"]
    dup = [i for i in iss if str(_val(i.code)) == "DUPLICATE_KEYS"]
    assert dup and sum(i.count for i in dup) == e["DUPLICATE_KEYS"]
    assert all(i.params.get("distinct_keys") == 1 for i in dup)
    # sin valores de celdas en los params (PII)
    assert "99123456814" not in repr([i.params for i in iss])
    # ninguna severidad bloqueante
    assert not [i for i in iss if str(_val(i.severity)) == "blocking"]


def test_b_emptied_by_normalize(tmp_path):
    res = core.run_recipe(_recipe("b"), INPUTS, tmp_path)
    em = [i for i in res.issues if str(_val(i.code)) == "INVALID_VALUES" and i.params.get("reason") == "emptied_by_normalize"]
    assert len(em) == 1
    assert em[0].column == EXP["B"]["emptied"]["column"] and em[0].count == EXP["B"]["emptied"]["count"]
    assert str(_val(em[0].severity)) == "info"
    # el CUIL vacio original no cuenta como vaciado por la limpieza


def test_b_difiere_de_a_en_baja_con_espacios(tmp_path):
    """Sin compare, la baja con espacios (B6) no empareja con S7: la diferencia esta documentada en los esperados."""
    assert EXP["A"]["join"]["matched"] - EXP["B"]["join"]["matched"] == 1


def test_error_de_receta_tipos_distintos():
    with pytest.raises(core.RecipeDefinitionError) as ei:
        _recipe("error_tipos")
    errs = ei.value.errors
    assert [e.path for e in errs] == ["steps.0.on.0.right"]  # recipe-spec §5.5: el lado del par que no coincide
    e = errs[0]
    assert e.code == "type_mismatch"
    for title in ("Importe", "Nro Documento"):
        assert title in e.message_es
    for tech in ("nro_documento", "importe", "type_mismatch", "steps.", "Traceback", "pydantic", "DataFrame"):
        assert tech not in e.message_es, tech
