import zipfile
from datetime import date
from decimal import Decimal

import pytest
from core_helpers import col, find, inp, make_xlsx, recipe_dict

from app import core


def rec(columns, **kw):
    ins = [inp("dato", columns, **kw)]
    steps = [{"id": "sel", "op": "select", "input": "dato", "columns": [c["name"] for c in columns]}]
    return core.load_recipe(recipe_dict(ins, steps, "sel", [c["name"] for c in columns]))


def check(recipe, path, **kw):
    return core.validate_input(recipe, "dato", path, **kw)


def test_leading_zeros_preserved_and_native_numbers(tmp_path, run):
    p = make_xlsx(tmp_path / "f.xlsx", {"Hoja": [["id"], ["000123"], [103], [4.0], [" 0007 "]]})
    r = rec([col("id", normalize=["trim"])])
    assert check(r, p).status == "valid"
    data = recipe_dict([inp("dato", [col("id", normalize=["trim"])])],
                       [{"id": "sel", "op": "select", "input": "dato", "columns": ["id"]}], "sel", ["id"])
    res, out = run(data, {"dato": p})
    from openpyxl import load_workbook

    ws = load_workbook(out / "report.xlsx")["Salida"]
    assert [c.value for c in ws["A"]][1:] == ["000123", "103", "4", "0007"]
    assert all(c.data_type == "s" for c in ws["A"])


def test_decimals_local_separators_and_scale(tmp_path):
    rows = [["monto"], ["1.234,56"], ["10,5"], [99.1], [7], ["12,345"], ["abc"], ["$10,00"]]
    p = make_xlsx(tmp_path / "f.xlsx", {"Hoja": rows})
    rep = check(rec([col("monto", "decimal", on_invalid="warning")]), p)
    assert rep.status == "valid_with_warnings"
    assert find(rep.issues, "INVALID_VALUES", reason="scale_exceeded")[0].count == 1
    assert find(rep.issues, "INVALID_VALUES", reason="type")[0].count == 2


def test_ambiguous_and_text_dates_and_period(tmp_path):
    rows = [["f"], ["30/11/2026"], ["2026-11-01"], [date(2026, 11, 15)], ["13-13-2026"]]
    p = make_xlsx(tmp_path / "f.xlsx", {"Hoja": rows})
    rep = check(rec([col("f", "date", on_invalid="warning")], period_column="f"), p)
    assert find(rep.issues, "INVALID_VALUES", reason="type")[0].row_ref == 5
    assert rep.period is None  # hubo errores en la columna del período
    p = make_xlsx(tmp_path / "g.xlsx", {"Hoja": rows[:4]})
    rep = check(rec([col("f", "date")], period_column="f"), p)
    assert rep.period.date_from == date(2026, 11, 1) and rep.period.date_to == date(2026, 11, 30)
    assert rep.row_count == 3


def test_invalid_blocking_vs_warning_and_nulls(tmp_path):
    p = make_xlsx(tmp_path / "f.xlsx", {"Hoja": [["n", "t"], [1, "x"], ["no", None], [None, "y"]]})
    rep = check(rec([col("n", "integer", allow_null=False), col("t", allow_null=False)]), p)
    assert rep.status == "invalid"
    assert find(rep.issues, "INVALID_VALUES", reason="type")
    assert find(rep.issues, "INVALID_VALUES", reason="null_not_allowed")


def test_header_offset_blank_rows_and_row_refs(tmp_path):
    rows = [["Titulo del informe"], [], ["id", "otro"], ["a1", 1], [None, None], ["a2", "q"], ["a3", 2]]
    p = make_xlsx(tmp_path / "f.xlsx", {"Hoja": rows})
    r = rec([col("id", allow_null=False)], header_row=3)
    rep = check(r, p)
    assert rep.row_count == 3 and rep.empty_rows_skipped == 1 and rep.detected_columns == ["id"] and rep.unrecognized_columns == 1
    p2 = make_xlsx(tmp_path / "g.xlsx", {"Hoja": [["id"], ["a1"], [None], [" "], ["x"]]})
    rep = check(rec([col("id", allow_null=False)]), p2)
    assert rep.row_count == 2 and rep.empty_rows_skipped == 2


def test_header_matching_is_normalized_not_fuzzy(tmp_path):
    p = make_xlsx(tmp_path / "f.xlsx", {"Hoja": [["  Nro   Operación "], ["1"]]})
    assert check(rec([col("op", header="nro operación")]), p).status == "valid"
    rep = check(rec([col("op", header="nro operacion")]), p)  # sin tilde: no es equivalente
    assert rep.status == "invalid"


def test_missing_required_and_optional_column(tmp_path):
    p = make_xlsx(tmp_path / "f.xlsx", {"Hoja": [["id", "extra"], ["1", "z"]]})
    rep = check(rec([col("id"), col("falta")]), p)
    assert rep.status == "invalid"
    assert find(rep.issues, "MISSING_COLUMNS")[0].params["columns"] == ["falta"]
    rep = check(rec([col("id"), col("falta", required=False)]), p)
    assert rep.status == "valid" and find(rep.issues, "MISSING_COLUMNS")[0].severity.value == "info"


def test_header_not_found_and_sheet_not_found(tmp_path):
    p = make_xlsx(tmp_path / "f.xlsx", {"Hoja": [["x"], ["1"]]})
    assert find(check(rec([col("id")], header_row=7), p).issues, "HEADER_NOT_FOUND")
    assert find(check(rec([col("id")]), p).issues, "HEADER_NOT_FOUND")  # ningún título esperado
    rep = check(rec([col("x")], sheet="Otra"), p)
    assert find(rep.issues, "SHEET_NOT_FOUND")[0].params["available"] == ["Hoja"]


def test_sheet_by_index_skips_hidden(tmp_path):
    p = make_xlsx(tmp_path / "f.xlsx", {"Oculta": [["zz"], [1]], "Visible": [["id"], ["1"]]}, hidden=("Oculta",))
    rep = check(rec([col("id")], sheet=0), p)
    assert rep.status == "valid" and rep.sheet_name == "Visible"


def test_empty_file(tmp_path):
    p = make_xlsx(tmp_path / "f.xlsx", {"Hoja": [["id"]]})
    assert find(check(rec([col("id")]), p).issues, "EMPTY_FILE")
    p = make_xlsx(tmp_path / "g.xlsx", {"Hoja": []})
    assert check(rec([col("id")]), p).status == "invalid"


def test_not_xlsx_xlsm_corrupt_ole(tmp_path):
    r = rec([col("id")])
    txt = tmp_path / "a.xlsx"
    txt.write_text("id\n1\n")
    assert find(check(r, txt).issues, "FILE_NOT_XLSX", reason="not_zip")
    csv = tmp_path / "a.csv"
    csv.write_text("id\n1\n")
    assert find(check(r, csv).issues, "FILE_NOT_XLSX", reason="extension")
    xlsm = make_xlsx(tmp_path / "m.xlsm", {"Hoja": [["id"], ["1"]]})
    assert check(r, xlsm).issues[0].code.value == "FILE_HAS_MACROS"
    ole = tmp_path / "o.xlsx"
    ole.write_bytes(bytes.fromhex("D0CF11E0A1B11AE1") + b"\0" * 100)
    assert find(check(r, ole).issues, "FILE_NOT_XLSX", reason="encrypted")
    bad = tmp_path / "bad.xlsx"
    bad.write_bytes(b"PK\x03\x04" + b"garbage" * 20)
    assert check(r, bad).status == "invalid"
    assert check(r, bad).issues[0].code.value == "FILE_CORRUPT"


def test_disguised_macro_detected(tmp_path):
    src = make_xlsx(tmp_path / "s.xlsx", {"Hoja": [["id"], ["1"]]})
    dst = tmp_path / "d.xlsx"
    with zipfile.ZipFile(src) as zi, zipfile.ZipFile(dst, "w") as zo:
        for i in zi.infolist():
            zo.writestr(i, zi.read(i))
        zo.writestr("xl/vbaProject.bin", b"x")
    assert check(rec([col("id")]), dst).issues[0].code.value == "FILE_HAS_MACROS"


def test_zip_bomb_and_limits(tmp_path):
    src = make_xlsx(tmp_path / "s.xlsx", {"Hoja": [["id"], ["1"]]})
    bomb = tmp_path / "b.xlsx"
    with zipfile.ZipFile(src) as zi, zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as zo:
        for i in zi.infolist():
            zo.writestr(i.filename, zi.read(i))
        zo.writestr("xl/relleno.bin", b"\0" * (30 * 1024 * 1024))
    r = rec([col("id")])
    assert find(check(r, bomb).issues, "FILE_TOO_LARGE", reason="compression_ratio")
    assert find(check(r, bomb, limits=core.Limits(max_uncompressed_bytes=1000)).issues, "FILE_TOO_LARGE",
                reason="uncompressed")
    assert find(check(r, src, limits=core.Limits(max_file_bytes=10)).issues, "FILE_TOO_LARGE", reason="bytes")
    assert find(check(r, src, limits=core.Limits(max_zip_entries=2)).issues, "FILE_TOO_LARGE", reason="zip_entries")


def test_row_sheet_column_limits(tmp_path):
    p = make_xlsx(tmp_path / "f.xlsx", {"Hoja": [["id"], *[[str(i)] for i in range(10)]], "H2": [["x"]]})
    r = rec([col("id")])
    assert find(check(r, p, limits=core.Limits(max_rows_per_input=5)).issues, "TOO_MANY_ROWS", limit=5)
    assert find(check(r, p, limits=core.Limits(max_sheets=1)).issues, "TOO_MANY_SHEETS")
    assert find(check(r, p, limits=core.Limits(max_columns=0)).issues, "TOO_MANY_ROWS", kind="columns")


def test_recipe_max_rows_reduces_limit(tmp_path):
    p = make_xlsx(tmp_path / "f.xlsx", {"Hoja": [["id"], *[[str(i)] for i in range(10)]]})
    data = recipe_dict([inp("dato", [col("id")])], [{"id": "sel", "op": "select", "input": "dato", "columns": ["id"]}],
                       "sel", ["id"])
    data["limits"] = {"max_rows": 3}
    assert find(core.validate_input(core.load_recipe(data), "dato", p).issues, "TOO_MANY_ROWS", limit=3)


def test_validate_inputs_missing_unknown_and_keyerror(tmp_path):
    data = recipe_dict([inp("dato", [col("id")])], [{"id": "sel", "op": "select", "input": "dato", "columns": ["id"]}],
                       "sel", ["id"])
    r = core.load_recipe(data)
    rep = core.validate_inputs(r, {})
    assert rep.status == "invalid" and rep.issues[0].code.value == "INPUT_MISSING"
    with pytest.raises(ValueError):
        core.validate_inputs(r, {"otro": tmp_path / "x.xlsx"})
    with pytest.raises(KeyError):
        core.validate_input(r, "otro", tmp_path / "x.xlsx")


def test_decimal_is_exact_integer_scaled(tmp_path, run):
    p = make_xlsx(tmp_path / "f.xlsx", {"Hoja": [["m"], [0.1], [0.2], ["0,30"]]})
    data = recipe_dict([inp("dato", [col("m", "decimal")])],
                       [{"id": "tot", "op": "aggregate", "input": "dato", "group_by": [],
                         "measures": [{"fn": "sum", "field": "m", "as": "total"}]}], "tot", ["total"])
    res, out = run(data, {"dato": p})
    from openpyxl import load_workbook

    v = load_workbook(out / "report.xlsx")["Salida"]["A2"].value
    assert Decimal(str(v)) == Decimal("0.60")


def test_per_entry_limit_on_shared_strings(tmp_path, monkeypatch):
    src = make_xlsx(tmp_path / "s.xlsx", {"Hoja": [["id"], ["1"]]})
    big = tmp_path / "big.xlsx"
    with zipfile.ZipFile(src) as zi, zipfile.ZipFile(big, "w", zipfile.ZIP_DEFLATED) as zo:
        for i in zi.infolist():
            if i.filename != "xl/sharedStrings.xml":
                zo.writestr(i.filename, zi.read(i))
        zo.writestr("xl/sharedStrings.xml", b"<sst>" + b"a" * (3 * 1024 * 1024) + b"</sst>")
    import openpyxl

    def boom(*a, **k):
        raise AssertionError("no debe abrirse con openpyxl")

    monkeypatch.setattr("app.core.excel.reader.load_workbook", boom)
    lim = core.Limits(max_entry_uncompressed_bytes=1024 * 1024, max_compression_ratio=100_000)
    rep = check(rec([col("id")]), big, limits=lim)
    assert find(rep.issues, "FILE_TOO_LARGE", reason="zip_entry")
    assert openpyxl  # import usado


def test_detected_columns_never_leak_cell_text_and_sheets_visible_only(tmp_path):
    rows = [["Juan Perez 20-12345678-3", "otro dato"], ["x", "y"]]
    p = make_xlsx(tmp_path / "f.xlsx", {"Hoja": rows, "Oculta": [["z"]]}, hidden=("Oculta",))
    rep = check(rec([col("id")], header_row=1), p)
    assert rep.detected_columns == [] and find(rep.issues, "HEADER_NOT_FOUND")
    p = make_xlsx(tmp_path / "g.xlsx", {"Hoja": [["id", "Juan Perez", "otra"], ["1", "a", "b"]]})
    rep = check(rec([col("id"), col("falta")]), p)
    assert rep.detected_columns == ["id"] and rep.unrecognized_columns == 2
    assert "Juan Perez" not in repr(rep)
    rep = check(rec([col("id")], sheet="Oculta"), p)
    assert find(rep.issues, "SHEET_NOT_FOUND")[0].params["available"] == ["Hoja"]
