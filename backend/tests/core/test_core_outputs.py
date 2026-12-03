import json
import zipfile
from datetime import UTC, datetime

import pytest
from core_helpers import CTX, col, find, inp, load_example, make_xlsx, recipe_dict
from openpyxl import load_workbook

from app import core


def demo_files(tmp_path):
    if (tmp_path / "ventas.xlsx").exists():  # mismos bytes de entrada en ambas corridas
        return {"ventas": tmp_path / "ventas.xlsx", "turnos": tmp_path / "turnos.xlsx"}
    v = make_xlsx(tmp_path / "ventas.xlsx", {"Ventas": [
        ["operacion_id", "fecha", "sucursal", "importe"],
        ["op1", "01/11/2026", "Centro", "1.000,50"], ["op2", "01/11/2026", "Centro", "200,00"],
        ["op3", "02/11/2026", "Norte", "300,25"], ["op9", "02/11/2026", "Norte", "10,00"]]})
    t = make_xlsx(tmp_path / "turnos.xlsx", {"Turnos": [
        ["operacion_id", "canal"], ["OP1", "Web"], ["op2", "Sucursal"], ["op3", "Web"], ["op3", "Telefono"]]})
    return {"ventas": v, "turnos": t}


def run_demo(tmp_path, name, ctx=CTX):
    out = tmp_path / name
    out.mkdir()
    r = core.load_recipe(load_example("demo_prestamos"))
    return core.run_recipe(r, demo_files(tmp_path), out, context=ctx), out


def test_deterministic_bytes_and_manifest(tmp_path):
    r1, o1 = run_demo(tmp_path, "o1")
    r2, o2 = run_demo(tmp_path, "o2")
    for f in ("report.xlsx", "issues.xlsx"):
        assert (o1 / f).read_bytes() == (o2 / f).read_bytes()
    m1, m2 = (json.loads((o / "manifest.json").read_text()) for o in (o1, o2))
    for m in (m1, m2):
        m["metrics"].pop("duration_ms")
        for a in m["artifacts"]:
            a.pop("filename")
    assert m1 == m2
    assert [a.kind.value for a in r1.artifacts] == ["report", "issues", "manifest"]
    assert r1.artifacts[0].sha256 == r2.artifacts[0].sha256


def test_different_executed_at_changes_only_metadata(tmp_path):
    _, o1 = run_demo(tmp_path, "o1")
    later = core.RunContext(executed_at=datetime(2026, 12, 1, 9, 0, tzinfo=UTC), execution_id="exec-test")
    _, o2 = run_demo(tmp_path, "o2", later)

    def cells(p):
        wb = load_workbook(p)
        return {ws.title: [[c.value for c in r] for r in ws.iter_rows()] for ws in wb}

    assert cells(o1 / "report.xlsx") == cells(o2 / "report.xlsx")
    assert (o1 / "report.xlsx").read_bytes() != (o2 / "report.xlsx").read_bytes()


def test_demo_prestamos_end_to_end_values(tmp_path):
    res, out = run_demo(tmp_path, "o")
    assert res.status.value == "succeeded_with_warnings"
    assert res.metrics.headline.processed == 4
    assert res.metrics.headline.matched == 2  # op1, op2 (op3 tiene clave duplicada en turnos)
    assert res.metrics.headline.unmatched == 2
    assert find(res.issues, "DUPLICATE_KEYS")[0].count == 2
    assert find(res.issues, "UNMATCHED_ROWS", reason="duplicate_key")[0].count == 1
    assert not find(res.issues, "CONTROL_MISMATCH")
    wb = load_workbook(out / "report.xlsx")
    assert wb.sheetnames == ["Resumen por sucursal", "Detalle de operaciones"]
    rows = [[c.value for c in r] for r in wb["Resumen por sucursal"].iter_rows()]
    assert rows[0][0] == "Sucursal"
    assert rows[1:] == [["CENTRO", "SUCURSAL", 1, 200, 200], ["CENTRO", "WEB", 1, 1000.5, 1000.5],
                        ["NORTE", "Sin dato", 2, 310.25, 155.13]]
    assert res.metrics.headline.output_rows == {"Resumen por sucursal": 3, "Detalle de operaciones": 4}


def test_issues_workbook_spanish_summary_and_no_cell_values(tmp_path):
    res, out = run_demo(tmp_path, "o")
    wb = load_workbook(out / "issues.xlsx")
    assert wb.sheetnames == ["Resumen", "Observaciones", "Detalle"]
    resumen = [[c.value for c in r] for r in wb["Resumen"].iter_rows()]
    flat = " ".join(str(c) for r in resumen for c in r if c)
    assert "PENDIENTE_VALIDACIÓN_FUNCIONAL" in flat and "Terminó con observaciones" in flat
    assert res.input_hashes["ventas"] in flat
    obs = [[c.value for c in r] for r in wb["Observaciones"].iter_rows()]
    assert any("sin coincidencia" in str(r[1]) for r in obs[1:])
    detail = [[c.value for c in r] for r in wb["Detalle"].iter_rows()]
    assert detail[0] == ["Severidad", "Fuente / paso", "Archivo", "Fila Excel", "Columna", "Motivo", "Código"]
    assert any(r[3] == 5 for r in detail[1:])  # fila Excel 5 = op9
    everything = " ".join(str(c.value) for ws in wb for row in ws.iter_rows() for c in row)
    for sensitive in ("op9", "OP9", "Norte", "NORTE", "300,25", "Web"):
        assert sensitive not in everything


def test_manifest_has_hashes_and_no_row_data(tmp_path):
    res, out = run_demo(tmp_path, "o")
    m = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert m["status"] == "succeeded_with_warnings" and m["recipe_version"] == 1
    assert m["input_hashes"] == res.input_hashes and len(m["recipe_sha256"]) == 64
    assert m["execution_id"] == "exec-test" and m["executed_at"].startswith("2026-11-30T15:00")
    assert {a["kind"] for a in m["artifacts"]} == {"report", "issues"}
    text = (out / "manifest.json").read_text()
    assert "op9" not in text and "Norte" not in text


def test_inputs_are_immutable(tmp_path):
    files = demo_files(tmp_path)
    before = {k: p.read_bytes() for k, p in files.items()}
    out = tmp_path / "o"
    out.mkdir()
    core.run_recipe(core.load_recipe(load_example("demo_prestamos")), files, out, context=CTX)
    assert before == {k: p.read_bytes() for k, p in files.items()}


def test_failed_run_has_issues_and_manifest_but_no_report(tmp_path):
    files = demo_files(tmp_path)
    files["turnos"] = tmp_path / "turnos.xlsx"
    files["ventas"] = make_xlsx(tmp_path / "v2.xlsx", {"Otra": [["x"]]})
    out = tmp_path / "o"
    out.mkdir()
    res = core.run_recipe(core.load_recipe(load_example("demo_prestamos")), files, out, context=CTX)
    assert res.status.value == "failed" and res.metrics is None
    assert find(res.issues, "SHEET_NOT_FOUND")
    assert sorted(p.name for p in out.iterdir()) == ["issues.xlsx", "manifest.json"]


def test_out_dir_must_be_empty(tmp_path):
    out = tmp_path / "o"
    out.mkdir()
    (out / "x").write_text("a")
    with pytest.raises(ValueError):
        core.run_recipe(core.load_recipe(load_example("demo_prestamos")), demo_files(tmp_path), out, context=CTX)


def test_formula_injection_written_as_text(tmp_path, run):
    p = make_xlsx(tmp_path / "f.xlsx", {"Hoja": [["t"], ["=1+1"], ["+cmd"], ["-x"], ["@SUM(A1)"]]})
    data = recipe_dict([inp("dato", [col("t")])],
                       [{"id": "sel", "op": "select", "input": "dato", "columns": ["t"]}], "sel", ["t"])
    res, out = run(data, {"dato": p})
    ws = load_workbook(out / "report.xlsx")["Salida"]
    vals = [(c.value, c.data_type) for c in ws["A"]][1:]
    assert vals == [("=1+1", "s"), ("+cmd", "s"), ("-x", "s"), ("@SUM(A1)", "s")]
    with zipfile.ZipFile(out / "report.xlsx") as z:
        assert b"<f>" not in z.read("xl/worksheets/sheet1.xml")
        assert not any("vba" in n.lower() for n in z.namelist())


def test_run_does_not_log_cell_values(tmp_path, caplog):
    caplog.set_level("DEBUG")
    run_demo(tmp_path, "o")
    text = caplog.text
    for sensitive in ("op9", "Norte", "300,25"):
        assert sensitive not in text
