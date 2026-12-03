"""Validacion por archivo: cada caso adversario -> codigo, severidad y status esperados."""
from __future__ import annotations

import pytest
from conftest import FIXTURES, _val, assert_issues, case_inputs, core, load_json

CASES = []
for rid in ("demo_prestamos", "demo_referidos"):
    for name, c in load_json(FIXTURES / rid / "cases.json").items():
        if "validate" in c:
            CASES.append(pytest.param(rid, name, c, id=f"{rid}:{name}"))


@pytest.mark.parametrize("rid,name,case", CASES)
def test_validate_input_per_case(recipes, rid, name, case):
    recipe = recipes[rid]
    paths = case_inputs(rid, case)
    for input_id, exp in case["validate"].items():
        rep = core.validate_input(recipe, input_id, paths[input_id])
        assert _val(rep.status) == exp["status"], (name, input_id, rep.issues)
        if "row_count" in exp:
            assert rep.row_count == exp["row_count"]
        if "empty_rows_skipped" in exp:
            assert rep.empty_rows_skipped == exp["empty_rows_skipped"]
        assert_issues(rep.issues, exp.get("issues", []), where=name)
        if exp["status"] == "invalid":
            assert any(_val(i.severity) == "blocking" for i in rep.issues)
        # sin datos de celdas en params (PII)
        for i in rep.issues:
            assert "OP-0000" not in str(i.params) and "Sucursal" not in str(i.params)


def test_validate_ok_period_and_columns(recipes):
    rep = core.validate_input(recipes["demo_prestamos"], "ventas", FIXTURES / "demo_prestamos" / "ventas_ok.xlsx")
    assert _val(rep.status) == "valid" and rep.issues == []
    assert rep.sheet_name == "Ventas" and rep.row_count == 12
    assert str(rep.period.date_from) == "2026-11-28" and str(rep.period.date_to) == "2026-11-30"


def test_validate_failed_files_report_no_period(recipes):
    rep = core.validate_input(recipes["demo_prestamos"], "ventas", FIXTURES / "demo_prestamos" / "ventas_valores_invalidos.xlsx")
    assert rep.period is None  # fecha invalida: no se declara periodo "con certeza"


def test_validate_inputs_missing_required(recipes):
    r = core.validate_inputs(recipes["demo_prestamos"], {"ventas": FIXTURES / "demo_prestamos" / "ventas_ok.xlsx"})
    assert _val(r.status) == "invalid"
    assert any(_val(i.code) == "INPUT_MISSING" and i.input_id == "turnos" and _val(i.severity) == "blocking" for i in r.issues)


def test_validate_inputs_unknown_input_raises(recipes):
    with pytest.raises(ValueError):
        core.validate_inputs(recipes["demo_prestamos"], {"zzz": FIXTURES / "demo_prestamos" / "ventas_ok.xlsx"})


def test_validate_input_unknown_id_is_keyerror(recipes):
    with pytest.raises(KeyError):
        core.validate_input(recipes["demo_prestamos"], "zzz", FIXTURES / "demo_prestamos" / "ventas_ok.xlsx")


def test_limits_file_too_large(recipes):
    rep = core.validate_input(recipes["demo_prestamos"], "ventas", FIXTURES / "demo_prestamos" / "ventas_ok.xlsx",
                              limits=core.Limits(max_file_bytes=1000))
    assert any(_val(i.code) == "FILE_TOO_LARGE" and _val(i.severity) == "blocking" for i in rep.issues)


def test_limits_too_many_rows(recipes):
    rep = core.validate_input(recipes["demo_prestamos"], "ventas", FIXTURES / "demo_prestamos" / "ventas_ok.xlsx",
                              limits=core.Limits(max_rows_per_input=5))
    assert any(_val(i.code) == "TOO_MANY_ROWS" and _val(i.severity) == "blocking" for i in rep.issues)


def test_limits_too_many_sheets(recipes):
    rep = core.validate_input(recipes["demo_prestamos"], "ventas", FIXTURES / "demo_prestamos" / "ventas_variantes_ok.xlsx",
                              limits=core.Limits(max_sheets=1))
    assert any(_val(i.code) == "TOO_MANY_SHEETS" for i in rep.issues)
