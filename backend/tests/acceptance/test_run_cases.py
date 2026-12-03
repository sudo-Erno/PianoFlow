"""Ejecucion completa: reporte esperado (calculado a mano), estados, issues, auditoria."""
from __future__ import annotations

import json
from decimal import Decimal

import pytest
from conftest import (
    FIXTURES,
    _val,
    artifact,
    assert_issues,
    case_inputs,
    core,
    load_json,
    read_sheet,
    run,
    sha256,
)

P = FIXTURES / "demo_prestamos"
PCASES = load_json(P / "cases.json")
RCASES = load_json(FIXTURES / "demo_referidos" / "cases.json")
EXPECTED = load_json(P / "expected_report.json")

ALL = [pytest.param("demo_prestamos", n, c, id=f"demo_prestamos:{n}") for n, c in PCASES.items() if "run" in c] + \
      [pytest.param("demo_referidos", n, c, id=f"demo_referidos:{n}") for n, c in RCASES.items() if "run" in c]


def _cell(v):
    """Normaliza una celda leida: decimales a Decimal exacto (via repr), fechas a ISO, resto tal cual."""
    if isinstance(v, bool) or v is None:
        return v
    if isinstance(v, (int, float)):
        return Decimal(repr(v))
    if hasattr(v, "date") and callable(v.date):
        return v.date().isoformat()
    if hasattr(v, "isoformat"):
        return v.isoformat()
    return v


# columnas numericas (decimales exactos) por hoja de salida
NUMERIC_COLS = {"Resumen por sucursal": {2, 3, 4}, "Detalle de operaciones": {4}}


def sub(tmp_path, name):
    d = tmp_path / name
    d.mkdir()
    return d


def _rows(path, sheet):
    rows, ws = read_sheet(path, sheet)
    return rows[0], rows[1:], ws


# --------------------------------------------------------------------------- reporte esperado exacto
def test_ok_report_equals_hand_computed(recipes, tmp_path):
    case = {"inputs": EXPECTED["inputs"]}
    res, out = run(recipes["demo_prestamos"], "demo_prestamos", case, tmp_path)
    assert _val(res.status) == EXPECTED["run"]["status"]
    report = artifact(res, "report")
    assert report and report.exists()
    for sheet, exp in EXPECTED["sheets"].items():
        headers, rows, _ = _rows(report, sheet)
        assert list(headers) == exp["headers"]
        got = [[_cell(c) for c in r] for r in rows]
        want = []
        for r in exp["rows"]:
            want.append([Decimal(x) if j in NUMERIC_COLS[sheet] else x for j, x in enumerate(r)])
        # fechas: el reporte puede traer fecha nativa -> ISO via _cell
        assert len(got) == len(want), (sheet, len(got), len(want))
        for g, w in zip(got, want, strict=True):
            assert g == w, (sheet, g, w)  # igualdad EXACTA de decimales: tolerancia 0 (ADR-0009)
    # totales de control
    _, det, _ = _rows(report, "Detalle de operaciones")
    assert sum(Decimal(repr(r[4])) for r in det) == Decimal(EXPECTED["totals"]["importe_total"])
    _, res_rows, _ = _rows(report, "Resumen por sucursal")
    assert sum(Decimal(repr(r[3])) for r in res_rows) == Decimal(EXPECTED["totals"]["importe_total"])
    assert sum(r[2] for r in res_rows) == EXPECTED["totals"]["operaciones"]


def test_ok_headline_and_issues(recipes, tmp_path):
    res, _ = run(recipes["demo_prestamos"], "demo_prestamos", {"inputs": EXPECTED["inputs"]}, tmp_path)
    h = res.metrics.headline
    exp = EXPECTED["run"]["headline"]
    assert (h.processed, h.matched, h.unmatched, h.excluded) == (exp["processed"], exp["matched"], exp["unmatched"], exp["excluded"])
    assert h.duplicates in (0, None)
    assert h.output_rows == exp["output_rows"]
    assert_issues(res.issues, EXPECTED["run"]["issues"])
    assert not any(_val(i.severity) == "blocking" for i in res.issues)


def test_number_formats_and_text_cells(recipes, tmp_path):
    res, _ = run(recipes["demo_prestamos"], "demo_prestamos", {"inputs": EXPECTED["inputs"]}, tmp_path)
    _, ws = read_sheet(artifact(res, "report"), "Detalle de operaciones")
    assert ws["A2"].data_type == "s" and ws["A2"].number_format == "@"
    assert ws["E2"].number_format == "#,##0.00"
    assert ws["B2"].number_format == "dd/mm/yyyy"


# --------------------------------------------------------------------------- casos (ok/adversarios)
@pytest.mark.parametrize("rid,name,case", ALL)
def test_run_per_case(recipes, tmp_path, rid, name, case):
    exp = case["run"]
    res, out = run(recipes[rid], rid, case, tmp_path)
    assert _val(res.status) == exp["status"], (name, res.issues)
    if exp.get("no_report"):
        # un fallo bloqueante NO produce un reporte apto para uso operativo
        assert artifact(res, "report") is None and not (out / "report.xlsx").exists()
        assert any(_val(i.severity) == "blocking" for i in res.issues)
        return
    assert artifact(res, "report") is not None
    h = res.metrics.headline
    for k, v in exp.get("headline", {}).items():
        assert getattr(h, k) == v, (name, k, getattr(h, k), v)
    assert_issues(res.issues, exp.get("issues", []), where=name)
    assert not any(_val(i.severity) == "blocking" for i in res.issues)
    if "resumen_rows" in exp:
        sheet = "Resumen por sucursal" if rid == "demo_prestamos" else "Resumen"
        ref_dec = {"demo_prestamos": {3, 4}}
        _, rows, _ = _rows(artifact(res, "report"), sheet)
        got = [[_cell(c) for c in r] for r in rows]
        for want in exp["resumen_rows"]:
            w = [Decimal(x) if isinstance(x, str) and j in ref_dec.get(rid, ()) else x for j, x in enumerate(want)]
            assert w in got, (name, w, got)
    if "importe_total" in exp:
        _, rows, _ = _rows(artifact(res, "report"), "Resumen por sucursal")
        assert sum(Decimal(repr(r[3])) for r in rows) == Decimal(exp["importe_total"])
    if "detalle_rows" in exp:
        _, rows, _ = _rows(artifact(res, "report"), "Detalle")
        assert len(rows) == exp["detalle_rows"]


def test_variantes_same_report_as_ok(recipes, tmp_path):
    """Encabezados con otra capitalizacion/espacios, columna extra, filas vacias y hoja previa: mismo resultado."""
    ok, _ = run(recipes["demo_prestamos"], "demo_prestamos", {"inputs": EXPECTED["inputs"]}, sub(tmp_path, "a"))
    var, _ = run(recipes["demo_prestamos"], "demo_prestamos", PCASES["ventas_variantes_ok"], sub(tmp_path, "b"))
    for sheet in ("Resumen por sucursal", "Detalle de operaciones"):
        a = read_sheet(artifact(ok, "report"), sheet)[0]
        b = read_sheet(artifact(var, "report"), sheet)[0]
        assert a == b


# --------------------------------------------------------------------------- nada desaparece en silencio
NO_LOSS = [
    ("demo_prestamos", "ok", {"inputs": EXPECTED["inputs"]}),
    ("demo_prestamos", "turnos_duplicados", PCASES["turnos_duplicados"]),
    ("demo_prestamos", "ventas_ceros_iniciales", PCASES["ventas_ceros_iniciales"]),
]


@pytest.mark.parametrize("rid,name,case", NO_LOSS, ids=[f"{r}:{n}" for r, n, _ in NO_LOSS])
def test_prestamos_no_row_disappears(recipes, tmp_path, rid, name, case):
    res, _ = run(recipes[rid], rid, case, tmp_path)
    h, m = res.metrics.headline, res.metrics
    n_in = m.input_rows["ventas"]
    _, detail, _ = _rows(artifact(res, "report"), "Detalle de operaciones")
    # filas del detalle + filas excluidas == filas de entrada (join left sin filtros en esta receta)
    assert len(detail) + h.excluded == n_in == h.processed
    assert h.matched + h.unmatched == h.processed          # emparejadas + no encontradas == entrada
    js = _join(m, "relacion")
    assert js.left_rows == n_in and js.output_rows == js.left_rows
    assert js.matched + js.unmatched_left == js.left_rows
    # cada fila no emparejada aparece como "Sin dato" en el detalle
    assert sum(1 for r in detail if r[3] == "Sin dato") == h.unmatched
    # y el total por importe se conserva (control del reporte contra la entrada)
    _, resumen, _ = _rows(artifact(res, "report"), "Resumen por sucursal")
    assert sum(r[2] for r in resumen) == n_in
    assert sum(Decimal(repr(r[3])) for r in resumen) == sum(Decimal(repr(r[4])) for r in detail)
    # y el motor lo informa: sin issues UNMATCHED la cuenta de no emparejadas seria 0
    unmatched_issue = sum(i.count for i in res.issues if _val(i.code) == "UNMATCHED_ROWS"
                          and i.params.get("side") == "left")
    assert unmatched_issue == h.unmatched


REF_NO_LOSS = [("ok", RCASES["ok"]), ("referidos_duplicados", RCASES["referidos_duplicados"]),
               ("altas_duplicadas", RCASES["altas_duplicadas"])]


@pytest.mark.parametrize("name,case", REF_NO_LOSS, ids=[n for n, _ in REF_NO_LOSS])
def test_referidos_no_row_disappears(recipes, tmp_path, name, case):
    res, _ = run(recipes["demo_referidos"], "demo_referidos", case, tmp_path)
    m, h = res.metrics, res.metrics.headline
    n_in = m.input_rows["referidos"]
    # filas de entrada == filas que siguen en el detalle + filas excluidas por deduplicacion
    _, detail, _ = _rows(artifact(res, "report"), "Detalle")
    assert len(detail) + h.excluded == n_in
    assert m.step_rows["referidos_unicos"] + h.excluded == n_in
    # la exclusion esta reportada (issue + detalle en issues.xlsx)
    if h.excluded:
        assert any(_val(i.code) == "DUPLICATE_KEYS" and i.step_id == "referidos_unicos" for i in res.issues)
        _assert_issue_detail_rows(res, "DUPLICATE_KEYS", min_rows=h.excluded)
    js = _join(m, "cruce")
    assert js.left_rows == m.step_rows["referidos_unicos"] == js.output_rows
    # con_alta + sin_alta == referidos unicos
    _, resumen, _ = _rows(artifact(res, "report"), "Resumen")
    assert sum(r[1] for r in resumen) == js.left_rows
    assert sum(r[2] for r in resumen) == js.matched


def _join(metrics, step_id):
    """metrics.joins es una lista ordenada de métricas por cruce (ADR-0015 §1.4)."""
    return next(j for j in metrics.joins if j.step_id == step_id)


def _assert_issue_detail_rows(res, code, min_rows):
    rows, _ = read_sheet(artifact(res, "issues"), "Detalle")
    col = list(rows[0]).index("Código")  # por encabezado: la posición de columnas no es contrato
    hits = [r for r in rows[1:] if r and r[col] is not None and str(r[col]).upper().find(code) >= 0]
    assert len(hits) >= min_rows, f"Detalle de issues.xlsx no lista las {min_rows} filas de {code}"


def test_unmatched_rows_listed_in_issues_detail(recipes, tmp_path):
    res, _ = run(recipes["demo_prestamos"], "demo_prestamos", {"inputs": EXPECTED["inputs"]}, tmp_path)
    _assert_issue_detail_rows(res, "UNMATCHED_ROWS", min_rows=2)


# --------------------------------------------------------------------------- auditoria / determinismo / seguridad
def test_manifest_hashes_and_no_input_mutation(recipes, tmp_path):
    paths = case_inputs("demo_prestamos", {"inputs": EXPECTED["inputs"]})
    before = {k: sha256(p) for k, p in paths.items()}
    res, out = run(recipes["demo_prestamos"], "demo_prestamos", {"inputs": EXPECTED["inputs"]}, tmp_path)
    assert res.input_hashes == before
    assert before == {k: sha256(p) for k, p in paths.items()}   # entradas intactas
    man = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert man["recipe_id"] == "demo_prestamos" and man["recipe_version"] == res.recipe_version
    assert man["input_hashes"] == before
    # artefactos con hash verificable
    for a in res.artifacts:
        assert sha256(a.path) == a.sha256 or a.kind == "manifest"  # el manifest no puede contener su propio hash
    # el manifest no contiene datos de filas
    txt = (out / "manifest.json").read_text(encoding="utf-8")
    assert "OP-0000" not in txt and "Sucursal Demo" not in txt.replace("SUCURSAL", "")


def test_issues_params_have_no_cell_values(recipes, tmp_path):
    for name in ("turnos_duplicados", "ventas_ceros_iniciales"):
        res, _ = run(recipes["demo_prestamos"], "demo_prestamos", PCASES[name], sub(tmp_path, name))
        blob = json.dumps([dict(i.params) for i in res.issues])
        assert "OP-0000" not in blob and "000101" not in blob and "SUCURSAL" not in blob.upper()


def test_issues_xlsx_always_present_and_failed_has_no_report(recipes, tmp_path):
    res, out = run(recipes["demo_prestamos"], "demo_prestamos", PCASES["ventas_falta_columna"], tmp_path)
    assert _val(res.status) == "failed"
    assert (out / "issues.xlsx").exists() and (out / "manifest.json").exists()
    assert not (out / "report.xlsx").exists()
    obs, _ = read_sheet(out / "issues.xlsx", "Observaciones")
    text = " ".join(str(c) for r in obs for c in r if c)
    # mensaje en espanol para el operador/soporte, sin trazas tecnicas
    assert "importe" in text.lower()
    for bad in ("Traceback", "Exception", "DataFrame", "left join"):
        assert bad not in text


def test_run_is_deterministic(recipes, tmp_path):
    a, _ = run(recipes["demo_prestamos"], "demo_prestamos", {"inputs": EXPECTED["inputs"]}, sub(tmp_path, "a"))
    b, _ = run(recipes["demo_prestamos"], "demo_prestamos", {"inputs": EXPECTED["inputs"]}, sub(tmp_path, "b"))
    for sheet in EXPECTED["sheets"]:
        assert read_sheet(artifact(a, "report"), sheet)[0] == read_sheet(artifact(b, "report"), sheet)[0]
    da, db = a.model_dump(mode="json"), b.model_dump(mode="json")
    for d in (da, db):
        d["metrics"].pop("duration_ms")
        for art in d["artifacts"]:
            for k in ("path", "sha256", "size_bytes"):
                art.pop(k)
    assert da == db


def test_run_requires_nonexistent_inputs_not_crash(recipes, tmp_path):
    """Falta una entrada requerida: failed + INPUT_MISSING, sin excepcion."""
    out = tmp_path / "o"
    out.mkdir()
    res = core.run_recipe(recipes["demo_prestamos"], {"ventas": P / "ventas_ok.xlsx"}, out)
    assert _val(res.status) == "failed"
    assert any(_val(i.code) == "INPUT_MISSING" for i in res.issues)
    assert not (out / "report.xlsx").exists()


def test_recipe_declares_rounding(recipes):
    assert str(_val(recipes["demo_prestamos"].numeric.rounding)) == "half_up"
