from core_helpers import col, find, inp, make_xlsx, recipe_dict
from openpyxl import load_workbook


def setup(tmp_path, left, right, cardinality="N:1", how="left", on_unmatched="report", on_dup="report", rcols=None):
    lp = make_xlsx(tmp_path / "l.xlsx", {"Hoja": [["k", "v"], *left]})
    rp = make_xlsx(tmp_path / "r.xlsx", {"Hoja": [["k", "w"], *right]})
    step = {"id": "cru", "op": "join", "left": "izq", "right": "der", "on": ["k"], "how": how,
            "cardinality": cardinality, "on_unmatched": on_unmatched, "on_duplicate_key": on_dup}
    if rcols is not None:
        step["right_columns"] = rcols
    data = recipe_dict([inp("izq", [col("k"), col("v", "integer")]), inp("der", [col("k"), col("w")])],
                       [step], "cru", ["k", "v", "w"], match_step="cru")
    return data, {"izq": lp, "der": rp}


def rows_of(out):
    ws = load_workbook(out / "report.xlsx")["Salida"]
    return [[c.value for c in r] for r in ws.iter_rows()][1:]


def test_n_to_1_all_matched(tmp_path, run):
    data, files = setup(tmp_path, [["a", 1], ["a", 2], ["b", 3]], [["a", "X"], ["b", "Y"]])
    res, out = run(data, files)
    assert res.status.value == "succeeded"
    assert rows_of(out) == [["a", 1, "X"], ["a", 2, "X"], ["b", 3, "Y"]]
    js = res.metrics.joins[0]
    assert js.step_id == "cru" and js.label == "cru"
    assert (js.left_rows, js.output_rows, js.matched, js.unmatched_left) == (3, 3, 3, 0)
    assert res.metrics.headline.matched == 3 and res.metrics.headline.unmatched == 0


def test_1_to_1_ok_and_unmatched_reported_not_dropped(tmp_path, run):
    data, files = setup(tmp_path, [["a", 1], ["z", 2]], [["a", "X"], ["q", "Y"]], cardinality="1:1")
    res, out = run(data, files)
    assert res.status.value == "succeeded_with_warnings"
    assert rows_of(out) == [["a", 1, "X"], ["z", 2, "Sin dato"]]  # fila conservada, nunca descartada
    um = find(res.issues, "UNMATCHED_ROWS", side="left")[0]
    assert um.count == 1 and um.row_ref == 3 and um.severity.value == "warning"
    ur = find(res.issues, "UNMATCHED_ROWS", side="right")[0]
    assert ur.severity.value == "info" and ur.row_ref == 3
    assert res.metrics.joins[0].unmatched_right == 1


def test_unmatched_error_policy_blocks(tmp_path, run):
    data, files = setup(tmp_path, [["a", 1], ["z", 2]], [["a", "X"]], on_unmatched="error")
    res, out = run(data, files)
    assert res.status.value == "failed" and not (out / "report.xlsx").exists()
    assert find(res.issues, "UNMATCHED_ROWS")[0].severity.value == "blocking"


def test_inner_join_removes_but_reports(tmp_path, run):
    data, files = setup(tmp_path, [["a", 1], ["z", 2]], [["a", "X"]], how="inner")
    res, out = run(data, files)
    assert rows_of(out) == [["a", 1, "X"]]
    assert find(res.issues, "UNMATCHED_ROWS", side="left")[0].count == 1
    assert res.metrics.joins[0].output_rows == 1


def test_duplicate_right_keys_report_policy(tmp_path, run):
    data, files = setup(tmp_path, [["a", 1], ["b", 2], ["b", 3]], [["a", "X"], ["a", "Y"], ["b", "Z"]])
    res, out = run(data, files)
    assert res.status.value == "succeeded_with_warnings"
    dk = find(res.issues, "DUPLICATE_KEYS")[0]
    assert dk.count == 2 and dk.params["distinct_keys"] == 1 and dk.params["side"] == "right"
    um = find(res.issues, "UNMATCHED_ROWS", reason="duplicate_key")[0]
    assert um.count == 1
    # no hay expansión: sigue habiendo 3 filas
    assert rows_of(out) == [["a", 1, "Sin dato"], ["b", 2, "Z"], ["b", 3, "Z"]]
    assert res.metrics.joins[0].output_rows == 3
    assert res.metrics.headline.duplicates == 2


def test_duplicate_right_keys_error_policy(tmp_path, run):
    data, files = setup(tmp_path, [["a", 1]], [["a", "X"], ["a", "Y"]], on_dup="error")
    res, out = run(data, files)
    assert res.status.value == "failed"
    cv = find(res.issues, "CARDINALITY_VIOLATION")[0]
    assert cv.severity.value == "blocking" and cv.params["expected"] == "N:1" and cv.params["side"] == "right"
    assert not (out / "report.xlsx").exists()


def test_1_to_1_duplicate_on_left_side(tmp_path, run):
    data, files = setup(tmp_path, [["a", 1], ["a", 2], ["b", 3]], [["a", "X"], ["b", "Y"]], cardinality="1:1")
    res, out = run(data, files)
    dk = find(res.issues, "DUPLICATE_KEYS")[0]
    assert dk.params["side"] == "left" and dk.count == 2
    assert rows_of(out) == [["a", 1, "Sin dato"], ["a", 2, "Sin dato"], ["b", 3, "Y"]]
    assert find(res.issues, "UNMATCHED_ROWS", reason="duplicate_key")[0].count == 2


def test_1_to_n_expansion_is_declared_and_allowed(tmp_path, run):
    data, files = setup(tmp_path, [["a", 1], ["b", 2]], [["a", "X"], ["a", "Y"], ["b", "Z"]], cardinality="1:N")
    res, out = run(data, files)
    assert res.status.value == "succeeded"
    assert rows_of(out) == [["a", 1, "X"], ["a", 1, "Y"], ["b", 2, "Z"]]
    assert res.metrics.joins[0].output_rows == 3 and res.metrics.joins[0].left_rows == 2


def test_empty_keys_never_match_and_are_reported(tmp_path, run):
    data, files = setup(tmp_path, [["a", 1], [None, 2]], [["a", "X"], [None, "N"]])
    res, out = run(data, files)
    assert rows_of(out) == [["a", 1, "X"], ["Sin dato", 2, "Sin dato"]]
    ek = find(res.issues, "EMPTY_KEY_VALUES")
    assert {i.params["side"] for i in ek} == {"left", "right"}
    left = next(i for i in ek if i.params["side"] == "left")
    assert left.count == 1 and res.metrics.joins[0].null_key_rows == 2


def test_right_columns_subset_and_composite_key(tmp_path, run):
    lp = make_xlsx(tmp_path / "l.xlsx", {"Hoja": [["k1", "k2", "v"], ["a", "1", 1], ["a", "2", 2]]})
    rp = make_xlsx(tmp_path / "r.xlsx", {"Hoja": [["k1", "k2", "w", "x"], ["a", "2", "W", "X"]]})
    step = {"id": "cru", "op": "join", "left": "izq", "right": "der", "on": ["k1", "k2"], "how": "left",
            "cardinality": "1:1", "on_unmatched": "report", "on_duplicate_key": "error", "right_columns": ["w"]}
    data = recipe_dict([inp("izq", [col("k1"), col("k2"), col("v", "integer")]),
                        inp("der", [col("k1"), col("k2"), col("w"), col("x")])], [step], "cru", ["v", "w"])
    res, out = run(data, {"izq": lp, "der": rp})
    assert rows_of(out) == [[1, "Sin dato"], [2, "W"]]
    assert find(res.issues, "UNMATCHED_ROWS")[0].count == 1


def test_leading_zero_keys_do_not_match_without_explicit_normalize(tmp_path, run):
    lp = make_xlsx(tmp_path / "l.xlsx", {"Hoja": [["k", "v"], [103, 1]]})
    rp = make_xlsx(tmp_path / "r.xlsx", {"Hoja": [["k", "w"], ["000103", "X"]]})
    step = {"id": "cru", "op": "join", "left": "izq", "right": "der", "on": ["k"], "how": "left",
            "cardinality": "N:1", "on_unmatched": "report", "on_duplicate_key": "report"}
    base = [inp("izq", [col("k"), col("v", "integer")]), inp("der", [col("k"), col("w")])]
    res, _ = run(recipe_dict(base, [step], "cru", ["k"]), {"izq": lp, "der": rp})
    assert find(res.issues, "UNMATCHED_ROWS", side="left")
    base = [inp("izq", [col("k", normalize=["strip_leading_zeros"]), col("v", "integer")]),
            inp("der", [col("k", normalize=["strip_leading_zeros"]), col("w")])]
    res, _ = run(recipe_dict(base, [step], "cru", ["k"]), {"izq": lp, "der": rp})
    assert not find(res.issues, "UNMATCHED_ROWS", side="left")


def test_null_key_column_not_allowed_is_empty_key_values_at_read(tmp_path, run):
    lp = make_xlsx(tmp_path / "l.xlsx", {"Hoja": [["k", "v"], [None, 1]]})
    rp = make_xlsx(tmp_path / "r.xlsx", {"Hoja": [["k", "w"], ["a", "X"]]})
    step = {"id": "cru", "op": "join", "left": "izq", "right": "der", "on": ["k"], "how": "left",
            "cardinality": "N:1", "on_unmatched": "report", "on_duplicate_key": "report"}
    data = recipe_dict([inp("izq", [col("k", allow_null=False), col("v", "integer")]),
                        inp("der", [col("k"), col("w")])], [step], "cru", ["k"])
    res, _ = run(data, {"izq": lp, "der": rp})
    assert res.status.value == "failed"
    assert find(res.issues, "EMPTY_KEY_VALUES") and not find(res.issues, "INVALID_VALUES")
