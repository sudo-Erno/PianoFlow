from datetime import date

from core_helpers import codes, col, find, inp, make_xlsx, recipe_dict
from openpyxl import load_workbook


def sheet_rows(out, name="Salida"):
    ws = load_workbook(out / "report.xlsx")[name]
    return [[c.value for c in r] for r in ws.iter_rows()][1:]


def one(tmp_path, rows, columns, steps, out_ds, out_cols, **kw):
    p = make_xlsx(tmp_path / "in.xlsx", {"Hoja": rows})
    return recipe_dict([inp("dato", columns)], steps, out_ds, out_cols, **kw), {"dato": p}


def test_select_rename_normalize(tmp_path, run):
    data, files = one(
        tmp_path, [["id", "nom", "zz"], [" ab ", " Ñandú  X ", 1]],
        [col("id"), col("nom"), col("zz", "integer")],
        [{"id": "sel", "op": "select", "input": "dato", "columns": ["nom", "id"]},
         {"id": "ren", "op": "rename", "input": "sel", "mapping": {"nom": "nombre"}},
         {"id": "nor", "op": "normalize", "input": "ren",
          "columns": {"nombre": ["trim", "collapse_whitespace", "upper", "strip_accents"], "id": ["trim", "upper"]}}],
        "nor", ["nombre", "id"])
    res, out = run(data, files)
    assert res.status.value == "succeeded"
    assert sheet_rows(out) == [["ÑANDU X", "AB"]]  # ADR-0016: strip_accents conserva la ñ


def test_normalize_digits_and_strip_zeros_and_empty_as_null(tmp_path, run):
    data, files = one(
        tmp_path, [["d"], ["0012-3"], ["000"], ["abc"]], [col("d")],
        [{"id": "nor", "op": "normalize", "input": "dato",
          "columns": {"d": ["digits_only", "strip_leading_zeros", "empty_as_null"]}}], "nor", ["d"])
    res, out = run(data, files)
    assert sheet_rows(out) == [["123"], ["0"], ["Sin dato"]]


def test_filter_reports_exclusions_and_null_semantics(tmp_path, run):
    rows = [["suc", "monto", "f"], ["A", "10,00", "01/11/2026"], ["B", "250,00", "02/11/2026"],
            ["A", None, "03/11/2026"], ["C", "99,99", "04/11/2026"]]
    cols = [col("suc"), col("monto", "decimal"), col("f", "date")]
    steps = [{"id": "fil", "op": "filter", "input": "dato", "match": "all", "reason": "Monto menor a 100",
              "conditions": [{"column": "monto", "op": "lt", "value": "100.00"},
                             {"column": "suc", "op": "in", "values": ["A", "C"]}]}]
    data, files = one(tmp_path, rows, cols, steps, "fil", ["suc"])
    res, out = run(data, files)
    ex = find(res.issues, "ROWS_EXCLUDED")[0]
    assert ex.count == 2 and ex.row_ref == 3 and ex.params["reason"] == "Monto menor a 100"
    assert sheet_rows(out) == [["A"], ["C"]]
    assert res.metrics.headline.excluded == 2
    assert res.metrics.step_rows["fil"] == 2


def test_filter_any_date_and_null_ops(tmp_path, run):
    rows = [["f", "t"], ["01/11/2026", "x"], ["10/11/2026", None], ["20/11/2026", "y"]]
    steps = [{"id": "fil", "op": "filter", "input": "dato", "match": "any", "reason": "r",
              "conditions": [{"column": "f", "op": "gte", "value": "2026-11-20"},
                             {"column": "t", "op": "is_null"}]}]
    data, files = one(tmp_path, rows, [col("f", "date"), col("t")], steps, "fil", ["f"])
    res, out = run(data, files)
    assert [r[0].date() for r in sheet_rows(out)] == [date(2026, 11, 10), date(2026, 11, 20)]


def test_aggregate_group_by_sort_nulls_and_all_fns(tmp_path, run):
    rows = [["g", "m"], ["b", "10,00"], ["a", "5,50"], [None, "1,00"], ["a", None], ["b", "20,01"]]
    meas = [{"fn": "count", "as": "n"}, {"fn": "count", "field": "m", "as": "nn"},
            {"fn": "sum", "field": "m", "as": "s"}, {"fn": "min", "field": "m", "as": "mn"},
            {"fn": "max", "field": "m", "as": "mx"}, {"fn": "mean", "field": "m", "as": "av", "scale": 2}]
    steps = [{"id": "agg", "op": "aggregate", "input": "dato", "group_by": ["g"], "measures": meas}]
    data, files = one(tmp_path, rows, [col("g", allow_null=True), col("m", "decimal")], steps, "agg",
                      ["g", "n", "nn", "s", "mn", "mx", "av"])
    res, out = run(data, files)
    got = sheet_rows(out)
    assert [r[0] for r in got] == ["a", "b", "Sin dato"]
    assert got[0][1:5] == [2, 1, 5.5, 5.5]
    assert got[1][3] == 30.01
    assert got[1][6] == 15.01  # 15,005 -> half_up
    nulls = find(res.issues, "INVALID_VALUES", reason="nulls_ignored_in_sum")
    assert nulls and nulls[0].severity.value == "info"


def test_aggregate_mean_half_even_vs_half_up(tmp_path, run):
    rows = [["m"], ["0,01"], ["0,02"]]  # promedio 0,015
    steps = [{"id": "agg", "op": "aggregate", "input": "dato", "group_by": [],
              "measures": [{"fn": "mean", "field": "m", "as": "av", "scale": 2}]}]
    d1, f1 = one(tmp_path, rows, [col("m", "decimal")], steps, "agg", ["av"], rounding="half_up")
    r1, o1 = run(d1, f1)
    d2, f2 = one(tmp_path, rows, [col("m", "decimal")], steps, "agg", ["av"], rounding="half_even")
    r2, o2 = run(d2, f2)
    assert sheet_rows(o1) == [[0.02]] and sheet_rows(o2) == [[0.02]]  # 0,015 -> half_even = 0,02 (par)
    rows = [["m"], ["0,02"], ["0,03"]]  # 0,025
    d1, f1 = one(tmp_path, rows, [col("m", "decimal")], steps, "agg", ["av"], rounding="half_up")
    d2, f2 = one(tmp_path, rows, [col("m", "decimal")], steps, "agg", ["av"], rounding="half_even")
    assert sheet_rows(run(d1, f1)[1]) == [[0.03]]
    assert sheet_rows(run(d2, f2)[1]) == [[0.02]]


def test_deduplicate_first_none_and_empty_key(tmp_path, run):
    rows = [["id", "v"], ["a", 1], ["b", 2], ["a", 3], ["a", 4], [None, 5]]
    cols = [col("id"), col("v", "integer")]
    for keep, expected, removed in (("first", [["a", 1], ["b", 2], ["Sin dato", 5]], 2), ("none", [["b", 2], ["Sin dato", 5]], 3)):
        steps = [{"id": "ded", "op": "deduplicate", "input": "dato", "keys": ["id"], "keep": keep, "report": "warning"}]
        data, files = one(tmp_path, rows, cols, steps, "ded", ["id", "v"])
        res, out = run(data, files)
        assert res.status.value == "succeeded_with_warnings"
        dk = find(res.issues, "DUPLICATE_KEYS")[0]
        assert dk.count == 3 and dk.params["distinct_keys"] == 1  # filas afectadas
        assert find(res.issues, "ROWS_EXCLUDED")[0].count == removed
        assert find(res.issues, "EMPTY_KEY_VALUES")
        assert sheet_rows(out) == expected


def test_calculate_decimal_rounding_and_division_by_zero(tmp_path, run):
    rows = [["a", "b"], ["10,00", "3,00"], ["1,00", "0,00"], ["2,00", None]]
    expr = {"op": "round", "decimals": 2, "args": [{"op": "div", "args": [{"column": "a"}, {"column": "b"}]}]}
    steps = [{"id": "cal", "op": "calculate", "input": "dato", "column": "r", "type": "decimal", "scale": 2,
              "expr": expr}]
    data, files = one(tmp_path, rows, [col("a", "decimal"), col("b", "decimal")], steps, "cal", ["a", "r"])
    res, out = run(data, files)
    assert [r[1] for r in sheet_rows(out)] == [3.33, None, None]
    dz = find(res.issues, "INVALID_VALUES", reason="division_by_zero")[0]
    assert dz.count == 1 and dz.row_ref == 3 and dz.severity.value == "warning"


def test_calculate_half_up_vs_half_even_and_literal_and_integer(tmp_path, run):
    rows = [["a"], ["1,05"], ["2,50"]]
    expr = {"op": "mul", "args": [{"column": "a"}, {"value": "0.5"}]}  # 0,525 y 1,25
    steps = [{"id": "cal", "op": "calculate", "input": "dato", "column": "r", "type": "decimal", "scale": 2,
              "expr": expr}]
    d, f = one(tmp_path, rows, [col("a", "decimal")], steps, "cal", ["r"], rounding="half_up")
    assert [r[0] for r in sheet_rows(run(d, f)[1])] == [0.53, 1.25]
    d, f = one(tmp_path, rows, [col("a", "decimal")], steps, "cal", ["r"], rounding="half_even")
    assert [r[0] for r in sheet_rows(run(d, f)[1])] == [0.52, 1.25]
    steps = [{"id": "cal", "op": "calculate", "input": "dato", "column": "r", "type": "integer",
              "expr": {"op": "round", "decimals": 0, "args": [{"column": "a"}]}}]
    d, f = one(tmp_path, rows, [col("a", "decimal")], steps, "cal", ["r"])
    assert [r[0] for r in sheet_rows(run(d, f)[1])] == [1, 3]


def test_validate_rules_and_severity(tmp_path, run):
    rows = [["id", "m"], ["a", "10,00"], ["a", "5,00"]]
    cols = [col("id"), col("m", "decimal")]
    steps = [{"id": "val", "op": "validate", "input": "dato", "severity": "blocking",
              "rules": [{"rule": "unique", "columns": ["id"]},
                        {"rule": "sum_equals", "column": "m", "other_dataset": "dato", "other_column": "m"},
                        {"rule": "row_count_equals", "other_dataset": "dato"}]}]
    data, files = one(tmp_path, rows, cols, steps, "val", ["id"])
    res, out = run(data, files)
    assert res.status.value == "failed" and not (out / "report.xlsx").exists()
    assert (out / "issues.xlsx").exists() and (out / "manifest.json").exists()
    assert ("DUPLICATE_KEYS", "blocking") in codes(res.issues)
    assert not find(res.issues, "CONTROL_MISMATCH")
    steps[0]["rules"] = [{"rule": "sum_equals", "column": "m", "other_dataset": "dato", "other_column": "m",
                          "tolerance": "0"}, {"rule": "not_null", "columns": ["id"]}]
    steps[0]["severity"] = "warning"
    data, files = one(tmp_path, rows, cols, steps, "val", ["id"])
    assert run(data, files)[0].status.value == "succeeded"


def test_validate_sum_mismatch_reports_difference(tmp_path, run):
    p = make_xlsx(tmp_path / "x.xlsx", {"Hoja": [["m"], ["10,00"], ["5,00"]]})
    q = make_xlsx(tmp_path / "y.xlsx", {"Hoja": [["m"], ["10,00"], ["4,50"]]})
    steps = [{"id": "val", "op": "validate", "input": "da", "severity": "warning",
              "rules": [{"rule": "sum_equals", "column": "m", "other_dataset": "db", "other_column": "m"},
                        {"rule": "row_count_equals", "other_dataset": "db"}]}]
    data = recipe_dict([inp("da", [col("m", "decimal")]), inp("db", [col("m", "decimal")])], steps, "val", ["m"])
    res, _ = run(data, {"da": p, "db": q})
    cm = find(res.issues, "CONTROL_MISMATCH", rule="sum_equals")[0]
    assert cm.params["difference"] == "0.50" or cm.params["difference"] == "0.5"
    assert not find(res.issues, "CONTROL_MISMATCH", rule="row_count_equals")
