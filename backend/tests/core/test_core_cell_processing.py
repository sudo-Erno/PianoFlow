"""Preprocesamiento de entrada y posprocesamiento independiente por columna de salida."""

from __future__ import annotations

import copy
import zipfile

import pytest
from core_helpers import CTX, col, find, inp, make_xlsx, recipe_dict
from openpyxl import load_workbook

from app import core


def example():
    return recipe_dict([
        inp("personas", [col("documento", normalize=["digits_only"]), col("nombre", normalize=["lower"]), col("nota")]),
        inp("confirmaciones", [col("documento"), col("estado")]),
    ], [{"id": "cruce", "op": "join", "left": "personas", "right": "confirmaciones", "on": ["documento"],
         "how": "left", "cardinality": "N:1", "on_unmatched": "report", "on_duplicate_key": "report"}],
        "cruce", ["documento", "nombre", "estado", "nota"], match_step="cruce")


def single_source(column):
    name = column["name"]
    return recipe_dict([inp("datos", [column])],
                       [{"id": "seleccion", "op": "select", "input": "datos", "columns": [name]}],
                       "seleccion", [name])


def test_preprocessing_matches_rows_and_postprocessing_only_changes_selected_output_columns(tmp_path, run):
    left = make_xlsx(tmp_path / "personas.xlsx", {"Hoja": [["documento", "nombre", "nota"], ["00-123", "ana PEREZ", " No tocar "]]})
    right = make_xlsx(tmp_path / "confirmaciones.xlsx", {"Hoja": [["documento", "estado"], ["00123", "CONFIRMADO"]]})
    before = {p: p.read_bytes() for p in (left, right)}
    data = example()
    sheet = data["outputs"]["sheets"][0]
    sheet["columns"][0]["normalize"] = [{"fn": "pad_left", "length": 8}]
    sheet["columns"][1]["normalize"] = ["capitalize"]
    sheet["columns"][2]["normalize"] = ["lower"]
    untouched = copy.deepcopy(sheet)
    untouched["sheet_name"] = "Solo preprocesamiento"
    for column in untouched["columns"]:
        column.pop("normalize", None)
    data["outputs"]["sheets"].append(untouched)
    result, out = run(data, {"personas": left, "confirmaciones": right})
    assert result.metrics.headline.matched == 1 and result.metrics.headline.unmatched == 0
    wb = load_workbook(out / "report.xlsx")
    try:
        assert list(wb["Salida"].values)[1] == ("00000123", "Ana Perez", "confirmado", " No tocar ")
        assert list(wb["Solo preprocesamiento"].values)[1] == ("00123", "ana perez", "CONFIRMADO", " No tocar ")
        assert wb["Salida"]["A2"].data_type == "s"  # Mantiene los ceros iniciales.
    finally:
        wb.close()

    assert before == {p: p.read_bytes() for p in (left, right)}


def test_two_output_columns_can_transform_the_same_source_independently(tmp_path, run):
    file = make_xlsx(tmp_path / "texto.xlsx", {"Hoja": [["nombre"], ["mArIa peREZ"]]})
    data = single_source(col("nombre"))
    data["outputs"]["sheets"][0]["columns"] = [
        {"source": "nombre", "header": "Mayúsculas", "normalize": ["upper"]},
        {"source": "nombre", "header": "Minúsculas", "normalize": ["lower"]},
        {"source": "nombre", "header": "Original"},
    ]
    _, out = run(data, {"datos": file})
    wb = load_workbook(out / "report.xlsx")
    try:
        assert list(wb["Salida"].values)[1] == ("MARIA PEREZ", "maria perez", "mArIa peREZ")
    finally:
        wb.close()


def test_empty_results_of_postprocessing_are_reported_without_transforming_null_label(tmp_path, run):
    file = make_xlsx(tmp_path / "texto.xlsx", {"Hoja": [["texto", "orden"], ["---", 1], ["00012", 2], [None, 3], ["ID-003", 4]]})
    data = single_source(col("texto", allow_null=True))
    data["outputs"]["sheets"][0]["columns"][0]["normalize"] = ["digits_only"]
    result, out = run(data, {"datos": file})
    emptied = find(result.issues, "INVALID_VALUES", reason="emptied_by_normalize", phase="output")
    assert len(emptied) == 1 and emptied[0].count == 1
    assert result.status.value == "succeeded_with_warnings" and emptied[0].severity.value == "warning"
    assert emptied[0].params["sheet"] == "Salida"
    wb = load_workbook(out / "report.xlsx")
    try:
        assert list(wb["Salida"].values)[1:] == [("Sin dato",), ("00012",), ("Sin dato",), ("003",)]
    finally:
        wb.close()
    observations = load_workbook(out / "issues.xlsx")
    try:
        assert any("El posprocesamiento dejó 1 celda vacía" in str(row[1]) for row in observations["Observaciones"].values)
    finally:
        observations.close()


@pytest.mark.parametrize("rule", ["inventada", {"fn": "remove_chars", "chars": ""}, {"fn": "replace", "find": "", "with": "x"}])
def test_invalid_output_rules_identify_the_output_field(rule):
    data = single_source(col("texto"))
    data["outputs"]["sheets"][0]["columns"][0]["normalize"] = [rule]
    with pytest.raises(core.RecipeDefinitionError) as exc:
        core.load_recipe(data)
    assert any(e.path.startswith("outputs.sheets.0.columns.0.normalize") for e in exc.value.errors)


def test_postprocessing_rejects_numeric_columns_without_implicit_conversion():
    data = single_source(col("importe", "decimal"))
    data["outputs"]["sheets"][0]["columns"][0]["normalize"] = ["digits_only"]
    with pytest.raises(core.RecipeDefinitionError) as exc:
        core.load_recipe(data)
    assert any(e.path == "outputs.sheets.0.columns.0.normalize" and e.code == "type_mismatch" for e in exc.value.errors)


def test_postprocessing_is_deterministic_and_never_writes_formulas(tmp_path):
    file = make_xlsx(tmp_path / "texto.xlsx", {"Hoja": [["texto"], ["literal"]]})
    data = single_source(col("texto"))
    data["outputs"]["sheets"][0]["columns"][0]["normalize"] = [{"fn": "replace", "find": "literal", "with": "=1+1"}]
    recipe = core.load_recipe(data)
    outputs = [tmp_path / "primero", tmp_path / "segundo"]
    for output in outputs:
        output.mkdir()
        core.run_recipe(recipe, {"datos": file}, output, context=CTX)
    assert (outputs[0] / "report.xlsx").read_bytes() == (outputs[1] / "report.xlsx").read_bytes()
    wb = load_workbook(outputs[0] / "report.xlsx")
    try:
        assert wb["Salida"]["A2"].value == "=1+1" and wb["Salida"]["A2"].data_type == "s"
    finally:
        wb.close()
    with zipfile.ZipFile(outputs[0] / "report.xlsx") as book:
        assert b"<f>" not in book.read("xl/worksheets/sheet1.xml")
