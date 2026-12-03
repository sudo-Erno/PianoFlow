"""Receta estadisticas_consumo (ADR-0018) contra las hojas de Estadisticas_Dummy.xlsx (datos ficticios).

Esperados: fixtures/synthetic/estadisticas_consumo/expected.json (copiados de la planilla, no del motor).
Diferencias documentadas: orden alfabético de canales en «Cierre del Día» y redondeo de promedios.
"""
from __future__ import annotations

import pytest
from conftest import FIXTURES, REPO, _val, artifact, core, load_json, read_sheet

D = FIXTURES / "estadisticas_consumo"
EXP = load_json(D / "expected.json")
INPUTS = {"cichero": D / "cichero.xlsx", "sac": D / "sac.xlsx", "sucursales": D / "planilla_sucursales.xlsx"}


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    recipe = core.load_recipe(load_json(REPO / "recipes" / "examples" / "estadisticas_consumo.json"))
    return core.run_recipe(recipe, INPUTS, tmp_path_factory.mktemp("consumo"))


def _close(got, want, tol):
    if isinstance(want, (int, float)) and not isinstance(want, bool):
        return got is not None and abs(float(got) - float(want)) <= tol
    return got == want


@pytest.mark.parametrize("sheet", ["Ventas por CPJ", "Foto Mediodía", "Cierre del Día"])
def test_hoja_igual_a_la_planilla(result, sheet):
    rows, _ = read_sheet(artifact(result, "report"), sheet)
    want = EXP[sheet]
    assert len(rows) == len(want)
    got = {r[0]: r for r in rows[1:]}
    assert set(got) == {r[0] for r in want[1:]}
    if sheet != "Cierre del Día":  # orden de sucursales = orden de la planilla del operador
        assert [r[0] for r in rows[1:]] == [r[0] for r in want[1:]]
    else:
        assert rows[1][0] == "TOTAL"
    for w in want[1:]:
        for c, (g, e) in enumerate(zip(got[w[0]], w, strict=True)):
            tol = 0.006 if isinstance(e, float) and abs(e) >= 1 else 0.00006
            assert _close(g, e, tol), (sheet, w[0], want[0][c], g, e)


def test_estado_y_observaciones(result):
    assert str(_val(result.status)) == "succeeded_with_warnings"
    j = next(x for x in result.metrics.joins if x.step_id == "cruce")
    assert j.matched == j.left_rows == 100 and j.unmatched_right == 0
    codes = {str(_val(i.code)) for i in result.issues}
    assert "DIVISION_BY_ZERO" not in codes
    assert not [i for i in result.issues if i.params.get("reason") == "division_by_zero"]
    assert not [i for i in result.issues if str(_val(i.severity)) == "blocking"]
