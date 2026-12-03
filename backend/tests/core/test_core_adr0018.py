"""ADR-0018: constant, fill_null, filter.value_column, formato 0.00% y join con un resumen como entrada."""
import pytest
from core_helpers import col, find, inp, make_xlsx, recipe_dict
from openpyxl import load_workbook

from app import core


def rows_of(out, name="Salida"):
    ws = load_workbook(out / "report.xlsx")[name]
    return [[c.value for c in r] for r in ws.iter_rows()][1:]


def _data(tmp_path, steps, out_ds, out_cols):
    p = make_xlsx(tmp_path / "in.xlsx", {"Hoja": [
        ["canal", "fecha", "monto"],
        ["B", "01/11/2026", "10,00"], ["A", "02/11/2026", "20,00"], ["A", "02/11/2026", "5,00"]]})
    cols = [col("canal"), col("fecha", "date"), col("monto", "decimal")]
    return recipe_dict([inp("dato", cols)], steps, out_ds, out_cols), {"dato": p}


def test_ultimo_dia_con_constant_aggregate_join_y_value_column(tmp_path, run):
    steps = [
        {"id": "kk", "op": "constant", "input": "dato", "column": "uno", "type": "integer", "value": 1},
        {"id": "dia", "op": "aggregate", "input": "kk", "group_by": ["uno"],
         "measures": [{"fn": "max", "field": "fecha", "as": "fecha_dia"}]},
        {"id": "jj", "op": "join", "left": "kk", "right": "dia", "on": ["uno"], "how": "left", "cardinality": "N:1",
         "on_unmatched": "report", "on_duplicate_key": "report"},
        {"id": "hoy", "op": "filter", "input": "jj", "match": "all", "reason": "no es del día",
         "conditions": [{"column": "fecha", "op": "eq", "value_column": "fecha_dia"}]},
    ]
    res, out = run(*_data(tmp_path, steps, "hoy", ["canal", "monto"]))
    assert rows_of(out) == [["A", 20], ["A", 5]]
    assert find(res.issues, "ROWS_EXCLUDED")[0].count == 1


def test_join_con_resumen_a_la_izquierda_fill_null_y_total(tmp_path, run):
    steps = [
        {"id": "canales", "op": "aggregate", "input": "dato", "group_by": ["canal"],
         "measures": [{"fn": "count", "as": "n_mes"}]},
        {"id": "dia", "op": "filter", "input": "dato", "match": "all", "reason": "r",
         "conditions": [{"column": "canal", "op": "eq", "value": "A"}]},
        {"id": "ven", "op": "aggregate", "input": "dia", "group_by": ["canal"],
         "measures": [{"fn": "sum", "field": "monto", "as": "venta"}]},
        {"id": "jj", "op": "join", "left": "canales", "right": "ven", "on": ["canal"], "how": "left",
         "cardinality": "1:1", "on_unmatched": "report", "on_duplicate_key": "report"},
        {"id": "ceros", "op": "fill_null", "input": "jj", "values": {"venta": "0"}},
        {"id": "tot", "op": "aggregate", "input": "ceros", "group_by": [],
         "measures": [{"fn": "sum", "field": "venta", "as": "venta"}]},
        {"id": "tot_r", "op": "constant", "input": "tot", "column": "canal", "type": "string", "value": "TOTAL"},
        {"id": "tot_o", "op": "select", "input": "tot_r", "columns": ["canal", "venta"]},
        {"id": "can_o", "op": "select", "input": "ceros", "columns": ["canal", "venta"]},
        {"id": "todo", "op": "union", "inputs": ["tot_o", "can_o"]},
    ]
    data, files = _data(tmp_path, steps, "todo", ["canal", "venta"])
    data["outputs"]["sheets"][0]["columns"][1]["number_format"] = "0.00%"
    res, out = run(data, files)
    assert rows_of(out) == [["TOTAL", 25], ["A", 25], ["B", 0]]
    ws = load_workbook(out / "report.xlsx")["Salida"]
    assert ws["B2"].number_format == "0.00%"
    # fill_null es política explícita: no agrega observaciones propias
    assert not [i for i in res.issues if i.step_id == "ceros"]


@pytest.mark.parametrize("step,code", [
    ({"id": "ss", "op": "constant", "input": "dato", "column": "canal", "type": "string", "value": "x"},
     "column_collision"),
    ({"id": "ss", "op": "constant", "input": "dato", "column": "z", "type": "decimal", "value": "1.5"},
     "missing_scale"),
    ({"id": "ss", "op": "constant", "input": "dato", "column": "z", "type": "integer", "value": "1"},
     "type_mismatch"),
    ({"id": "ss", "op": "constant", "input": "dato", "column": "z", "type": "date", "value": "30/11/2026"},
     "type_mismatch"),
    ({"id": "ss", "op": "fill_null", "input": "dato", "values": {"nada": "0"}}, "unknown_column"),
    ({"id": "ss", "op": "fill_null", "input": "dato", "values": {"monto": 0}}, "type_mismatch"),
    ({"id": "ss", "op": "filter", "input": "dato", "match": "all", "reason": "r",
      "conditions": [{"column": "fecha", "op": "eq", "value_column": "monto"}]}, "type_mismatch"),
    ({"id": "ss", "op": "filter", "input": "dato", "match": "all", "reason": "r",
      "conditions": [{"column": "fecha", "op": "eq", "value_column": "nada"}]}, "unknown_column"),
])
def test_errores_de_receta(tmp_path, step, code):
    data, _ = _data(tmp_path, [step], "ss", ["canal"])
    with pytest.raises(core.RecipeDefinitionError) as ei:
        core.load_recipe(data)
    assert code in [e.code for e in ei.value.errors]


def test_value_column_no_admite_value_ni_in(tmp_path):
    data, _ = _data(tmp_path, [{"id": "ss", "op": "filter", "input": "dato", "match": "all", "reason": "r",
                                "conditions": [{"column": "fecha", "op": "in", "value_column": "fecha"}]}],
                    "ss", ["canal"])
    with pytest.raises(core.RecipeDefinitionError):
        core.load_recipe(data)
