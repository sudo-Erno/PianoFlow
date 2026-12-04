"""ADR-0016: limpiezas parametrizadas, claves de cruce por par y step normalize."""

from __future__ import annotations

import json

import pytest
from core_helpers import REPO, col, find, inp, make_xlsx, recipe_dict
from openpyxl import load_workbook

from app import core
from app.core.normalizers import normalize_value, parse_normalizer
from app.core.recipes.schema import Recipe

CASES = json.loads((REPO / "fixtures" / "synthetic" / "normalizer_cases.json").read_text(encoding="utf-8"))
ALL_FNS = {"trim", "collapse_whitespace", "remove_spaces", "upper", "lower", "capitalize", "strip_accents",
           "strip_leading_zeros", "digits_only", "alnum_only", "remove_chars", "replace", "pad_left", "keep_left",
           "keep_right", "empty_as_null"}


def _fns(case) -> set[str]:
    return {n if isinstance(n, str) else n["fn"] for n in case["normalizers"]}


def test_cases_file_covers_every_fn():
    assert set().union(*(_fns(c) for c in CASES)) == ALL_FNS


@pytest.mark.parametrize("case", CASES, ids=lambda c: json.dumps(c, ensure_ascii=False)[:70])
def test_normalizer_cases_match_engine(case):
    specs = [parse_normalizer(n) for n in case["normalizers"]]
    assert normalize_value(case["input"], specs) == case["expected"]


def _errors(data):
    return core.explain_recipe_errors(data)


def _recipe_with_norm(norm):
    return recipe_dict([inp("dato", [col("a", normalize=[norm])])], [
        {"id": "sel", "op": "select", "input": "dato", "columns": ["a"]}], "sel", ["a"])


@pytest.mark.parametrize("norm,ui,frag", [
    ({"fn": "remove_chars"}, "Quitar caracteres", "Caracteres a quitar"),
    ({"fn": "remove_chars", "chars": ""}, "Quitar caracteres", "entre 1 y 20"),
    ({"fn": "remove_chars", "chars": "a" * 21}, "Quitar caracteres", "entre 1 y 20"),
    ({"fn": "replace", "find": "x"}, "Reemplazar texto", "Reemplazar por"),
    ({"fn": "replace", "find": "", "with": "y"}, "Reemplazar texto", "Texto a buscar"),
    ({"fn": "pad_left", "length": 0}, "Completar a la izquierda", "entre 1 y 50"),
    ({"fn": "pad_left", "length": 5, "char": "ab"}, "Completar a la izquierda", "Carácter de relleno"),
    ({"fn": "keep_left", "length": 201}, "Quedarse con los primeros N caracteres", "entre 1 y 200"),
    ({"fn": "keep_right", "length": True}, "Quedarse con los últimos N caracteres", "número entero"),
    ({"fn": "trim", "chars": "x"}, "Quitar espacios al inicio y al final", "no admite"),
    ("remove_chars", "Quitar caracteres", "necesita indicar"),
])
def test_normalizer_param_errors_use_ui_names(norm, ui, frag):
    errs = _errors(_recipe_with_norm(norm))
    assert len(errs) == 1, errs
    msg = errs[0]["message_es"]
    assert errs[0]["code"] == "invalid_value" and f"«{ui}»" in msg and frag in msg
    assert "remove_chars" not in msg and "pad_left" not in msg


def test_unknown_fn_is_a_recipe_error():
    errs = _errors(_recipe_with_norm("sql_injection"))
    assert errs and "no existe" in errs[0]["message_es"]


def test_normalizer_json_roundtrip_is_stable():
    data = recipe_dict([inp("dato", [col("a", normalize=["trim", {"fn": "keep_left", "length": 3}, {"fn": "upper"}])])],
                       [{"id": "sel", "op": "select", "input": "dato", "columns": ["a"]}], "sel", ["a"])
    dumped = Recipe.model_validate(data).model_dump(mode="json", by_alias=True)
    assert dumped["inputs"][0]["columns"][0]["normalize"] == ["trim", {"fn": "keep_left", "length": 3}, "upper"]


# ------------------------------------------------------------------ join por pares


def _pair_setup(tmp_path, left, right, on, lcols=None, rcols=None, **extra):
    lp = make_xlsx(tmp_path / "l.xlsx", {"Hoja": [["operacion_id", "v", "z"], *left]})
    rp = make_xlsx(tmp_path / "r.xlsx", {"Hoja": [["nro_operacion", "canal", "z2"], *right]})
    step = {"id": "cru", "op": "join", "left": "ventas", "right": "turnos", "on": on, "how": "left",
            "cardinality": "N:1", "on_unmatched": "report", "on_duplicate_key": "report", **extra}
    if rcols is not None:
        step["right_columns"] = rcols
    data = recipe_dict(
        [inp("ventas", lcols or [col("operacion_id"), col("v", "integer"), col("z")]),
         inp("turnos", [col("nro_operacion"), col("canal"), col("z2", "integer")])],
        [step], "cru", ["operacion_id", "v", "canal"], match_step="cru")
    return data, {"ventas": lp, "turnos": rp}


def _rows(out):
    ws = load_workbook(out / "report.xlsx")["Salida"]
    return [[c.value for c in r] for r in ws.iter_rows()][1:]


def test_pair_join_with_compare_keeps_original_values(tmp_path, run):
    on = [{"left": "operacion_id", "right": "nro_operacion", "compare": [{"fn": "remove_chars", "chars": "-"}]}]
    data, files = _pair_setup(tmp_path,
                              [["A-001", 1, "q"], ["a002", 2, "q"], ["A-003", 3, "q"]],
                              [["A001", "WEB", 1], ["A-002", "APP", 2]], on)
    data["steps"][0]["on"][0]["compare"].append("upper")
    res, out = run(data, files)
    assert res.status.value in ("succeeded", "succeeded_with_warnings")
    assert _rows(out) == [["A-001", 1, "WEB"], ["a002", 2, "APP"], ["A-003", 3, "Sin dato"]]
    js = res.metrics.joins[0]
    assert (js.left_rows, js.output_rows, js.matched, js.unmatched_left, js.unmatched_right) == (3, 3, 2, 1, 0)
    unm = find(res.issues, "UNMATCHED_ROWS", side="left")
    assert unm and unm[0].count == 1


def test_pair_join_applies_cleaning_to_result_and_downstream_without_changing_sources(tmp_path, run):
    on = [{"left": "operacion_id", "right": "nro_operacion",
           "compare": [{"fn": "remove_chars", "chars": "-"}], "apply_to_result": True}]
    data, files = _pair_setup(tmp_path,
                             [["00-001", 1, "q-q"], ["00-002", 2, "q-q"], ["---", 3, "q-q"]],
                             [["000-01", "W-EB", 1]], on, rcols=["nro_operacion", "canal"])
    original_bytes = {k: p.read_bytes() for k, p in files.items()}
    data["steps"].append({"id": "post", "op": "select", "input": "cru", "columns": ["operacion_id", "nro_operacion", "canal", "z"]})
    data["outputs"]["sheets"][0].update(dataset="post", columns=[
        {"source": c, "header": c} for c in ["operacion_id", "nro_operacion", "canal", "z"]])
    data["outputs"]["sheets"].append({"dataset": "ventas", "sheet_name": "Originales",
                                    "columns": [{"source": "operacion_id", "header": "original"}]})
    recipe = core.load_recipe(data)
    assert recipe.model_dump(mode="json")["steps"][0]["on"] == on
    res, out = run(data, files)
    assert _rows(out) == [["00001", "00001", "W-EB", "q-q"],
                          ["00002", "Sin dato", "Sin dato", "q-q"],
                          ["Sin dato", "Sin dato", "Sin dato", "q-q"]]
    assert res.metrics.joins[0].matched == 1
    assert res.metrics.joins[0].null_key_rows == 1
    assert find(res.issues, "INVALID_VALUES", reason="emptied_by_normalize")[0].count == 1
    wb = load_workbook(out / "report.xlsx")
    assert [r[0].value for r in list(wb["Originales"].rows)[1:]] == ["00-001", "00-002", "---"]
    assert wb["Salida"]["A2"].data_type == "s"
    wb.close()
    assert {k: p.read_bytes() for k, p in files.items()} == original_bytes


def test_pair_join_result_applies_non_idempotent_rule_only_once(tmp_path, run):
    on = [{"left": "operacion_id", "right": "nro_operacion",
           "compare": [{"fn": "replace", "find": "A", "with": "AA"}], "apply_to_result": True}]
    data, files = _pair_setup(tmp_path, [["A-1", 1, "q"]], [["A-1", "WEB", 1]], on)
    res, out = run(data, files)
    assert _rows(out) == [["AA-1", 1, "WEB"]]
    assert res.metrics.joins[0].matched == 1


def test_result_cleaning_requires_rules(tmp_path):
    data, _ = _pair_setup(tmp_path, [], [], [{"left": "operacion_id", "right": "nro_operacion", "apply_to_result": True}])
    errors = _errors(data)
    assert len(errors) == 1 and errors[0]["path"] == "steps.0.on.0"
    assert "al menos una limpieza" in errors[0]["message_es"]


def test_pair_join_duplicates_are_measured_on_compared_key(tmp_path, run):
    on = [{"left": "operacion_id", "right": "nro_operacion", "compare": [{"fn": "remove_chars", "chars": "-"}]}]
    # "A-1" y "A1" son distintas en crudo, pero iguales ya comparadas: duplicado en la derecha.
    data, files = _pair_setup(tmp_path, [["A1", 1, "q"]], [["A-1", "WEB", 1], ["A1", "APP", 2]], on)
    res, _ = run(data, files)
    dup = find(res.issues, "DUPLICATE_KEYS", side="right")
    assert dup and dup[0].count == 2 and dup[0].params["keys"] == ["operacion_id"]
    assert find(res.issues, "UNMATCHED_ROWS")  # la fila izquierda queda sin pareja por clave repetida


def test_pair_join_cardinality_error_on_compared_key(tmp_path, run):
    on = [{"left": "operacion_id", "right": "nro_operacion", "compare": [{"fn": "remove_chars", "chars": "-"}]}]
    data, files = _pair_setup(tmp_path, [["A1", 1, "q"]], [["A-1", "WEB", 1], ["A1", "APP", 2]], on,
                              on_duplicate_key="error")
    res, _ = run(data, files)
    assert find(res.issues, "CARDINALITY_VIOLATION")


def test_compare_emptying_a_key_counts_as_empty_key(tmp_path, run):
    on = [{"left": "operacion_id", "right": "nro_operacion", "compare": [{"fn": "remove_chars", "chars": "-"}]}]
    data, files = _pair_setup(tmp_path, [["---", 1, "q"], ["A1", 2, "q"]], [["A1", "WEB", 1]], on)
    res, _ = run(data, files)
    e = find(res.issues, "EMPTY_KEY_VALUES", side="left")
    assert e and e[0].count == 1
    assert res.metrics.joins[0].null_key_rows == 1


def test_pair_types_must_match(tmp_path):
    on = [{"left": "v", "right": "nro_operacion"}]
    data, _ = _pair_setup(tmp_path, [], [], on)
    errs = _errors(data)
    assert errs and errs[0]["code"] == "type_mismatch" and errs[0]["path"] == "steps.0.on.0.right"
    assert "tipos distintos" in errs[0]["message_es"]


def test_compare_only_on_strings(tmp_path):
    lcols = [col("operacion_id"), col("v", "integer"), col("z")]
    data = recipe_dict(
        [inp("ventas", lcols), inp("turnos", [col("nro_operacion"), col("canal"), col("z2", "integer")])],
        [{"id": "cru", "op": "join", "left": "ventas", "right": "turnos",
          "on": [{"left": "v", "right": "z2", "compare": ["trim"]}], "how": "left", "cardinality": "N:1",
          "on_unmatched": "report", "on_duplicate_key": "report"}], "cru", ["v"], match_step="cru")
    errs = _errors(data)
    assert errs and errs[0]["code"] == "type_mismatch" and "solo aplica a columnas de texto" in errs[0]["message_es"]


def test_unknown_pair_column_names_the_side(tmp_path):
    data, _ = _pair_setup(tmp_path, [], [], [{"left": "operacion_id", "right": "no_existe"}])
    errs = _errors(data)
    assert errs[0]["code"] == "unknown_column" and errs[0]["path"] == "steps.0.on.0.right"


def test_right_key_is_excluded_by_default_and_allowed_in_right_columns(tmp_path, run):
    on = [{"left": "operacion_id", "right": "nro_operacion"}]
    data, files = _pair_setup(tmp_path, [["A1", 1, "q"]], [["A1", "WEB", 1]], on)
    res, out = run(data, files)
    assert [c.value for c in load_workbook(out / "report.xlsx")["Salida"][1]] == ["operacion_id", "v", "canal"]
    data2, files2 = _pair_setup(tmp_path, [["A1", 1, "q"]], [["A1", "WEB", 1]], on, rcols=["nro_operacion", "canal"])
    data2["outputs"]["sheets"][0]["columns"] = [{"source": c, "header": c} for c in ("operacion_id", "nro_operacion")]
    res2, out2 = run(data2, files2)
    assert _rows(out2) == [["A1", "A1"]]


def test_right_key_in_right_columns_still_collides_with_left_name(tmp_path):
    data, _ = _pair_setup(tmp_path, [], [], [{"left": "operacion_id", "right": "nro_operacion"}],
                          rcols=["canal", "z2"], )
    data["inputs"][0]["columns"].append(col("canal"))
    errs = _errors(data)
    assert errs and errs[0]["code"] == "column_collision"


def test_mixed_composite_key_string_plus_pair(tmp_path, run):
    lp = make_xlsx(tmp_path / "l.xlsx", {"Hoja": [["suc", "doc", "v"], ["01", "99-1", 1], ["01", "99-2", 2],
                                                  ["02", "99-1", 3]]})
    rp = make_xlsx(tmp_path / "r.xlsx", {"Hoja": [["suc", "nro", "w"], ["01", "991", "X"], ["02", "991", "Y"]]})
    step = {"id": "cru", "op": "join", "left": "izq", "right": "der", "how": "left", "cardinality": "N:1",
            "on": ["suc", {"left": "doc", "right": "nro", "compare": [{"fn": "remove_chars", "chars": "-"}]}],
            "on_unmatched": "report", "on_duplicate_key": "report"}
    data = recipe_dict([inp("izq", [col("suc"), col("doc"), col("v", "integer")]),
                        inp("der", [col("suc"), col("nro"), col("w")])], [step], "cru", ["suc", "doc", "w"],
                       match_step="cru")
    res, out = run(data, {"izq": lp, "der": rp})
    assert _rows(out) == [["01", "99-1", "X"], ["01", "99-2", "Sin dato"], ["02", "99-1", "Y"]]
    unm = find(res.issues, "UNMATCHED_ROWS", side="left")
    assert unm and unm[0].count == 1 and unm[0].column == "suc, doc"


def test_string_on_keeps_serialization_and_hash_shape():
    r = Recipe.model_validate(recipe_dict(
        [inp("izq", [col("k")]), inp("der", [col("k"), col("w")])],
        [{"id": "cru", "op": "join", "left": "izq", "right": "der", "on": ["k"], "how": "left",
          "cardinality": "N:1", "on_unmatched": "report", "on_duplicate_key": "report"}], "cru", ["k"]))
    assert r.model_dump(mode="json")["steps"][0]["on"] == ["k"]


# ------------------------------------------------------------------ step normalize


def _norm_recipe(tmp_path, steps, out_cols, rows=None):
    p = make_xlsx(tmp_path / "d.xlsx", {"Hoja": [["doc", "nom"], *(rows or [["99-001", " Ana "], ["---", "   "], [None, "X"]])]})
    return recipe_dict([inp("dato", [col("doc"), col("nom")])], steps, steps[-1]["id"], out_cols), {"dato": p}


def test_normalize_into_keeps_original_and_reports_emptied(tmp_path, run):
    steps = [{"id": "lim", "op": "normalize", "label": "Limpiar documento", "input": "dato",
              "columns": {"doc": [{"fn": "remove_chars", "chars": "-"}, "empty_as_null"], "nom": ["trim", "empty_as_null"]},
              "into": {"doc": "doc_limpio"}}]
    data, files = _norm_recipe(tmp_path, steps, ["doc", "doc_limpio", "nom"])
    res, out = run(data, files)
    assert _rows(out) == [["99-001", "99001", "Ana"], ["---", "Sin dato", "Sin dato"], ["Sin dato", "Sin dato", "X"]]
    em = find(res.issues, "INVALID_VALUES", reason="emptied_by_normalize")
    assert {(i.column, i.count, i.severity.value) for i in em} == {("doc_limpio", 1, "info"), ("nom", 1, "info")}


def test_normalize_into_collision_and_non_string(tmp_path):
    steps = [{"id": "lim", "op": "normalize", "input": "dato", "columns": {"doc": ["trim"]}, "into": {"doc": "nom"}}]
    data, _ = _norm_recipe(tmp_path, steps, ["doc"])
    assert _errors(data)[0]["code"] == "column_collision"
    steps = [{"id": "lim", "op": "normalize", "input": "dato", "columns": {"doc": ["trim"]}, "into": {"nom": "x_nuevo"}}]
    data, _ = _norm_recipe(tmp_path, steps, ["doc"])
    assert _errors(data)[0]["code"] == "unknown_column"


def test_normalize_before_and_after_join_with_into(tmp_path, run):
    lp = make_xlsx(tmp_path / "l.xlsx", {"Hoja": [["doc", "v"], ["99-001", 1], ["99-002", 2]]})
    rp = make_xlsx(tmp_path / "r.xlsx", {"Hoja": [["doc", "w"], ["99001", " web "], ["99002", "APP"]]})
    steps = [
        {"id": "izq_lim", "op": "normalize", "input": "izq", "columns": {"doc": [{"fn": "remove_chars", "chars": "-"}]},
         "into": {"doc": "doc_limpio"}},
        {"id": "cru", "op": "join", "left": "izq_lim", "right": "der", "how": "left", "cardinality": "1:1",
         "on": [{"left": "doc_limpio", "right": "doc"}], "on_unmatched": "error", "on_duplicate_key": "error",
         "right_columns": ["w"]},
        {"id": "post", "op": "normalize", "input": "cru", "columns": {"w": ["trim", "upper"]}},
    ]
    data = recipe_dict([inp("izq", [col("doc"), col("v", "integer")]), inp("der", [col("doc"), col("w")])], steps,
                       "post", ["doc", "doc_limpio", "w"], match_step="cru")
    res, out = run(data, {"izq": lp, "der": rp})
    assert res.status.value == "succeeded"
    assert _rows(out) == [["99-001", "99001", "WEB"], ["99-002", "99002", "APP"]]
