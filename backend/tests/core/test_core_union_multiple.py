"""union, entrada múltiple, cruces encadenados, referencias hacia atrás, admin_messages, demo_consolidado."""

from __future__ import annotations

import json
import re

import pytest
from core_helpers import col, inp, load_example, make_xlsx, recipe_dict
from openpyxl import load_workbook

from app import core


def rows_of(out, sheet="Salida"):
    ws = load_workbook(out / "report.xlsx")[sheet]
    return [[c.value for c in r] for r in ws.iter_rows()][1:]


def _union_data(source=None, b_cols=None, **kw):
    a = inp("aa", [col("k"), col("v", "integer")])
    b = inp("bb", b_cols or [col("k"), col("v", "integer")])
    st = {"id": "todo", "op": "union", "inputs": ["aa", "bb"], **({"source_column": source} if source else {})}
    cols = ["k", "v"] + ([source] if source else [])
    return recipe_dict([a, b], [st], "todo", cols, **kw)


def _files(tmp_path):
    return {"aa": make_xlsx(tmp_path / "a.xlsx", {"Hoja": [["k", "v"], ["x", 1], ["y", 2]]}),
            "bb": make_xlsx(tmp_path / "b.xlsx", {"Hoja": [["k", "v"], ["z", 3]]})}


def test_union_ok_order_and_source(tmp_path, run):
    res, out = run(_union_data("origen"), _files(tmp_path))
    assert res.status.value == "succeeded"
    assert rows_of(out) == [["x", 1, "aa"], ["y", 2, "aa"], ["z", 3, "bb"]]


def test_union_incompatible_columns_and_types():
    d = _union_data(b_cols=[col("k"), col("w", "integer")])
    with pytest.raises(core.RecipeDefinitionError) as e:
        core.load_recipe(d)
    err = e.value.errors[0]
    assert err.code == "union_schema_mismatch" and err.path == "steps.0.inputs.1"
    assert "«w»" in err.message_es and "«v»" in err.message_es
    d = _union_data(b_cols=[col("k"), col("v", "decimal")])
    with pytest.raises(core.RecipeDefinitionError) as e:
        core.load_recipe(d)
    assert e.value.errors[0].code == "union_schema_mismatch"


def test_union_source_column_collision():
    with pytest.raises(core.RecipeDefinitionError) as e:
        core.load_recipe(_union_data("v"))
    assert e.value.errors[0].code == "column_collision"


def test_union_row_trace_in_issues(tmp_path, run):
    d = _union_data()
    d["inputs"][1]["columns"][0]["allow_null"] = False
    files = {"aa": make_xlsx(tmp_path / "a.xlsx", {"Hoja": [["k", "v"], ["x", 1]]}),
             "bb": make_xlsx(tmp_path / "b.xlsx", {"Hoja": [["k", "v"], ["z", 3]]})}
    d["steps"].append({"id": "val", "op": "validate", "input": "todo", "severity": "warning",
                       "rules": [{"rule": "unique", "columns": ["k"]}]})
    res, _ = run(d, files)
    assert res.status.value == "succeeded"


def _multi_data(max_files=3, source="archivo"):
    i = inp("ventas", [col("k"), col("v", "integer")], multiple={"max_files": max_files, "source_column": source})
    return recipe_dict([i], [{"id": "sel", "op": "select", "input": "ventas", "columns": ["k", "v", source]}],
                       "sel", ["k", "v", source])


def _part(tmp_path, n, rows):
    return make_xlsx(tmp_path / f"p{n}.xlsx", {"Hoja": [["k", "v"], *rows]})


def test_multiple_one_and_many(tmp_path, run):
    p1, p2 = _part(tmp_path, 1, [["a", 1]]), _part(tmp_path, 2, [["b", 2], ["c", 3]])
    res, out = run(_multi_data(), {"ventas": [p1]})
    assert rows_of(out) == [["a", 1, "1"]]
    res, out = run(_multi_data(), {"ventas": [p1, p2]})
    assert rows_of(out) == [["a", 1, "1"], ["b", 2, "2"], ["c", 3, "2"]]
    assert res.input_hashes["ventas#1"] and res.input_hashes["ventas#2"] and res.input_hashes["ventas"]


def test_multiple_too_many_files_and_not_multiple(tmp_path):
    ps = [_part(tmp_path, n, [["a", n]]) for n in range(1, 4)]
    rec = core.load_recipe(_multi_data(max_files=2))
    rep = core.validate_inputs(rec, {"ventas": ps})
    iss = rep.files["ventas"].issues[0]
    assert iss.code.value == "TOO_MANY_FILES" and iss.severity.value == "blocking"
    assert iss.params == {"limit": 2, "actual": 3} and rep.status.value == "invalid"
    single = core.load_recipe(recipe_dict([inp("ventas", [col("k"), col("v", "integer")])],
                                          [{"id": "sel", "op": "select", "input": "ventas", "columns": ["k"]}],
                                          "sel", ["k"]))
    rep = core.validate_inputs(single, {"ventas": ps[:2]})
    assert rep.files["ventas"].issues[0].code.value == "TOO_MANY_FILES"


def test_multiple_row_count_and_file_index_on_issue(tmp_path):
    p1 = _part(tmp_path, 1, [["a", 1]])
    p2 = _part(tmp_path, 2, [["b", "no_numero"], ["c", 3]])
    rec = core.load_recipe(_multi_data())
    rep = core.validate_inputs(rec, {"ventas": [p1, p2]})
    f = rep.files["ventas"]
    assert f.row_count == 3 and f.status.value == "invalid"
    bad = next(i for i in f.issues if i.code.value == "INVALID_VALUES")
    assert bad.file_index == 2 and bad.row_ref == 2


def test_multiple_source_column_collision():
    d = _multi_data(source="k")
    with pytest.raises(core.RecipeDefinitionError) as e:
        core.load_recipe(d)
    assert e.value.errors[0].code == "column_collision"


def _chain_data():
    a = inp("aa", [col("k"), col("g")])
    b = inp("bb", [col("k"), col("x")])
    c = inp("cc", [col("g"), col("z")])
    d = inp("dd", [col("z"), col("w")])
    j = lambda sid, left, right, on, rc, label=None: {  # noqa: E731
        "id": sid, "op": "join", "left": left, "right": right, "on": [on], "how": "left", "cardinality": "N:1",
        "on_unmatched": "report", "on_duplicate_key": "report", "right_columns": [rc],
        **({"label": label} if label else {})}
    steps = [j("j1", "aa", "bb", "k", "x", "Primer cruce"), j("j2", "j1", "cc", "g", "z"), j("j3", "j2", "dd", "z", "w")]
    data = recipe_dict([a, b, c, d], steps, "j3", ["k", "g", "x", "z", "w"], match_step=None)
    data["summary"]["match_steps"] = ["j1", "j2", "j3"]
    return data


def test_three_joins_metrics_per_join(tmp_path, run):
    files = {
        "aa": make_xlsx(tmp_path / "a.xlsx", {"Hoja": [["k", "g"], ["1", "g1"], ["2", "g2"], ["3", "g1"]]}),
        "bb": make_xlsx(tmp_path / "b.xlsx", {"Hoja": [["k", "x"], ["1", "X1"], ["2", "X2"]]}),
        "cc": make_xlsx(tmp_path / "c.xlsx", {"Hoja": [["g", "z"], ["g1", "z1"]]}),
        "dd": make_xlsx(tmp_path / "d.xlsx", {"Hoja": [["z", "w"], ["z1", "W1"]]}),
    }
    res, _ = run(_chain_data(), files)
    js = res.metrics.joins
    assert [(j.step_id, j.label) for j in js] == [("j1", "Primer cruce"), ("j2", "j2"), ("j3", "j3")]
    assert [(j.left_rows, j.matched, j.unmatched_left) for j in js] == [(3, 2, 1), (3, 2, 1), (3, 2, 1)]
    assert js[0].unmatched_right == 0 and js[0].duplicates_excluded == 0
    assert res.metrics.headline.matched == 2 and res.metrics.headline.unmatched == 1  # primer join


def test_forward_and_circular_references():
    d = _chain_data()
    d["steps"][0], d["steps"][2] = d["steps"][2], d["steps"][0]  # j3 primero: usa j2 que viene después
    errs = core.explain_recipe_errors(d)
    assert errs[0]["code"] == "forward_reference" and errs[0]["path"] == "steps.0.left"
    d = _chain_data()
    d["steps"][0]["left"] = "j1"
    assert core.explain_recipe_errors(d)[0]["code"] == "forward_reference"


def test_match_steps_must_be_joins():
    d = _chain_data()
    d["summary"]["match_steps"] = ["j1", "nada"]
    assert core.explain_recipe_errors(d)[0]["path"] == "summary.match_steps.1"


def test_admin_messages_spanish_no_pydantic():
    d = load_example("demo_prestamos")
    d["inputs"][0]["formats"] = ["csv"]
    del d["display_name"]
    d["steps"][0]["bogus"] = 1
    d["steps"][0]["how"] = "outer"
    d["steps"][0]["on"] = []
    d["inputs"][0]["header_row"] = "x"
    errs = core.explain_recipe_errors(d)
    assert errs
    text = " ".join(e["message_es"] for e in errs)
    for banned in ("Input should", "Field required", "validation error", "pydantic", "Extra inputs", "String should"):
        assert banned not in text
    assert all(e["message_es"] and re.search(r"[a-záéíóúñ]", e["message_es"]) for e in errs)
    assert {"missing_field", "unknown_field", "invalid_value"} <= {e["code"] for e in errs}


def test_admin_message_uses_labels_not_ids():
    d = load_example("demo_consolidado")
    d["steps"][0]["on"] = ["no_existe"]
    e = core.explain_recipe_errors(d)[0]
    assert e["code"] == "unknown_column" and e["path"] == "steps.0.on.0"
    assert "Cruce con turnos" in e["message_es"] and "rel_turnos" not in e["message_es"]
    assert "Ventas (archivo de ejemplo)" in e["message_es"]


def test_all_codes_have_hint():
    import pathlib

    from app.core.recipes.admin_messages import CODE_HINTS
    src = "".join(p.read_text() for p in pathlib.Path(core.__file__).parent.rglob("*.py"))
    emitted = set(re.findall(r'StepError\(\s*"([a-z_]+)"', src)) | set(re.findall(r'code="([a-z_]+)"', src))
    assert emitted - set(CODE_HINTS) <= set()


def test_demo_consolidado_end_to_end(tmp_path, run):
    rec = load_example("demo_consolidado")
    cols = [["operacion_id", "fecha", "sucursal", "importe"]]
    v1 = make_xlsx(tmp_path / "v1.xlsx", {"Ventas": [*cols, ["op3", "01/11/2026", "centro", "100,00"],
                                                      ["op1", "01/11/2026", " Norte ", "50,50"]]})
    v2 = make_xlsx(tmp_path / "v2.xlsx", {"Ventas": [*cols, ["op2", "02/11/2026", "Centro", "10,00"]]})
    v3 = make_xlsx(tmp_path / "v3.xlsx", {"Ventas": [*cols, ["op4", "02/11/2026", "Sur", "5,00"]]})
    t = make_xlsx(tmp_path / "t.xlsx", {"Turnos": [["operacion_id", "canal"], ["OP1", "Web"], ["OP2", "Web"],
                                                    ["OP3", "Sucursal"]]})
    s = make_xlsx(tmp_path / "s.xlsx", {"Sucursales": [["sucursal", "region"], ["Centro", "Metro"],
                                                         ["Norte", "Interior"]]})
    files = {"ventas": [v1, v2, v3], "turnos": t, "sucursales": s}
    res, out = run(rec, files)
    assert res.status.value == "succeeded_with_warnings"
    m = res.metrics
    assert m.headline.processed == 4 and m.input_rows["ventas"] == 4
    assert [(j.step_id, j.label, j.matched, j.unmatched_left) for j in m.joins] == [
        ("rel_turnos", "Cruce con turnos", 3, 1), ("rel_sucursales", "Cruce con sucursales", 3, 1)]
    detail = rows_of(out, "Detalle de operaciones")
    assert [r[0] for r in detail] == ["OP1", "OP2", "OP3", "OP4"]
    assert [r[6] for r in detail] == ["1", "2", "1", "3"]
    assert detail[3][3] == "Sin dato" and detail[3][4] == "Sin dato"
    resumen = rows_of(out, "Resumen por región")
    assert sum(r[2] for r in resumen) == 4
    assert json.loads((out / "manifest.json").read_text())["metrics"]["joins"][0]["step_id"] == "rel_turnos"


def test_multiple_stops_reading_when_row_budget_exhausted(tmp_path, monkeypatch):
    from app.core.excel import reader

    ps = [_part(tmp_path, n, [["a", 1], ["b", 2]]) for n in range(1, 4)]
    rec = core.load_recipe(_multi_data(max_files=3))
    calls: list[str] = []
    real = reader.read_input
    monkeypatch.setattr(reader, "read_input", lambda *a, **k: calls.append(a[1].name) or real(*a, **k))
    rep = core.validate_inputs(rec, {"ventas": ps}, limits=core.Limits(max_rows_per_input=3))
    f = rep.files["ventas"]
    codes = [(i.code.value, i.file_index, i.params.get("limit")) for i in f.issues]
    assert ("TOO_MANY_ROWS", 2, 3) in codes and calls == ["p1.xlsx", "p2.xlsx"]  # p3 nunca se lee
    calls.clear()
    rep = core.validate_inputs(rec, {"ventas": ps}, limits=core.Limits(max_rows_per_input=2))
    assert calls == ["p1.xlsx"]  # presupuesto agotado exactamente: p2 y p3 no se leen
    assert rep.files["ventas"].issues[0].code.value == "TOO_MANY_ROWS" and rep.files["ventas"].issues[0].file_index == 2


def test_union_total_rows_cap(tmp_path, run):
    res, _ = run(_union_data(), _files(tmp_path), limits=core.Limits(max_total_rows=2))
    assert res.status.value == "failed"
    i = next(i for i in res.issues if i.code.value == "TOO_MANY_ROWS")
    assert i.step_id == "todo" and i.params == {"limit": 2, "actual": 3}


def test_control_chars_and_reserved_sheet_names_are_recipe_errors():
    d = load_example("demo_prestamos")
    d["display_name"] = "Receta\x07 rara"
    d["inputs"][0]["columns"][0]["header"] = "col\ncorta"
    d["outputs"]["sheets"][0]["sheet_name"] = "History"
    d["outputs"]["sheets"][1]["sheet_name"] = "'Detalle"
    errs = core.explain_recipe_errors(d)
    by = {e["path"]: e for e in errs}
    assert "display_name" in by and "caracteres de control" in by["display_name"]["message_es"]
    assert "inputs.0.columns.0.header" in by
    assert "History" in by["outputs.sheets.0.sheet_name"]["message_es"]
    assert "apóstrofo" in by["outputs.sheets.1.sheet_name"]["message_es"]
    assert not any("\x07" in e["message_es"] or "\n" in e["message_es"] for e in errs)


def test_message_echoes_are_clean_and_truncated_and_error_list_capped():
    d = load_example("demo_consolidado")
    d["steps"][0]["k\x00\n" + "y" * 200] = 1
    e = core.explain_recipe_errors(d)
    assert e[0]["code"] == "unknown_field"
    assert "\x00" not in e[0]["path"] + e[0]["message_es"] and "\n" not in e[0]["path"] + e[0]["message_es"]
    assert len(e[0]["message_es"]) < 400 and "…" in e[0]["message_es"]
    d = load_example("demo_prestamos")
    d["inputs"][0]["columns"] = [{"name": f"c{n:03d}", "type": "nope", "required": True} for n in range(150)]
    e = core.explain_recipe_errors(d)
    assert len(e) == 101 and e[-1]["code"] == "too_many_errors" and "más" in e[-1]["message_es"]


def test_issues_detail_has_file_number_labels_and_readable_reason(tmp_path, run):
    from core_helpers import REPO

    d = REPO / "fixtures" / "synthetic" / "demo_consolidado"
    files = {"ventas": [d / f"ventas_parte{n}.xlsx" for n in (1, 2, 3)], "turnos": d / "turnos.xlsx",
             "sucursales": d / "sucursales.xlsx"}
    res, out = run(load_example("demo_consolidado"), files)
    ws = load_workbook(out / "issues.xlsx")["Detalle"]
    rows = [[c.value for c in r] for r in ws.iter_rows()]
    assert rows[0] == ["Severidad", "Fuente / paso", "Archivo", "Fila Excel", "Columna", "Motivo", "Código"]
    unm = [r for r in rows[1:] if r[6] == "UNMATCHED_ROWS" and r[0] == "Advertencia"]
    assert len(unm) == 5 and all(r[2] in (1, 2, 3) and r[3] for r in unm)
    assert any(r[2] != unm[0][2] for r in unm)  # provienen de partes distintas
    assert all("rel_" not in r[1] and r[5] for r in rows[1:]) and any("Cruce con turnos" in r[1] for r in unm)
    obs = [[c.value for c in r] for r in load_workbook(out / "issues.xlsx")["Observaciones"].iter_rows()]
    text = " ".join(str(c) for r in obs[1:] for c in r[:6])
    assert "rel_" not in text and "Hay 1 registros" not in text and "Cruce con turnos" in text


def test_partial_validation_reports_union_errors_even_without_outputs():
    d = _union_data(b_cols=[col("k"), col("w", "integer")])
    del d["outputs"]
    del d["summary"]["processed_input"]
    errs = core.explain_recipe_errors(d)
    codes = {e["code"] for e in errs}
    assert "union_schema_mismatch" in codes and "missing_field" in codes
    by_path = {e["path"]: e["message_es"] for e in errs}
    assert "Salidas" in by_path["outputs"] and "Fuente procesada" in by_path["summary.processed_input"]


RAW = re.compile(r"(?<![«\w])(steps|outputs|inputs|file_basename|summary|processed_input|sheet_name|display_name"
                 r"|header_row|source_column|match_steps|null_label)(?![\w»])")


def test_message_es_never_shows_raw_json_field_names():
    d = load_example("demo_prestamos")
    for k in ("outputs", "schema_version"):
        del d[k]
    d["steps"][0]["how"] = "outer"
    d["inputs"][0]["header_row"] = 0
    d["summary"] = {"match_step": "relacion", "match_steps": ["relacion"]}
    d["numeric"] = {}
    errs = core.explain_recipe_errors(d)
    assert errs
    for e in errs:
        assert not RAW.search(e["message_es"]), e["message_es"]
    d = load_example("demo_prestamos")
    d["outputs"] = {"sheets": []}
    for e in core.explain_recipe_errors(d):
        assert not RAW.search(e["message_es"]), e["message_es"]


def test_issue_messages_pluralize():
    from app.core.issues import Issue, IssueCode, Severity
    from app.core.messages import describe_issue

    def msg(n):
        return describe_issue(Issue(code=IssueCode.UNMATCHED_ROWS, severity=Severity.WARNING, step_id="s",
                                    count=n, params={"side": "left"}))
    assert "Hay 1 registro sin" in msg(1) and "Hay 3 registros sin" in msg(3)
    one = describe_issue(Issue(code=IssueCode.ROWS_EXCLUDED, severity=Severity.INFO, count=1, params={"reason": "x"}))
    assert "Se excluyó 1 fila" in one
