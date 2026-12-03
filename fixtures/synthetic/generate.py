#!/usr/bin/env python3
"""Genera los fixtures sinteticos de PianoFlow (datos 100% ficticios).

Uso (desde la raiz del repo):
    uv run --with openpyxl python fixtures/synthetic/generate.py
    uv run --with openpyxl python fixtures/synthetic/generate.py --perf-rows 200000 --perf-dir /ruta/fuera/del/repo

Determinista: sin fecha/hora actual, sin aleatoriedad no sembrada; los ZIP se
reescriben con marcas de tiempo fijas, por lo que dos corridas dan bytes identicos.

IMPORTANTE: los valores esperados (EXPECTED_* y CASES) estan escritos A MANO,
calculados con aritmetica Decimal en el comentario de cada bloque, y NO
usan el motor de recetas. Ver fixtures/synthetic/README.md.
PENDIENTE_VALIDACION_FUNCIONAL: todo es ficticio.
"""
from __future__ import annotations

import argparse
import io
import json
import random
import zipfile
from datetime import date, datetime
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
from pathlib import Path

from openpyxl import Workbook

ROOT = Path(__file__).resolve().parent
FIXED_DT = datetime(2026, 11, 30, 0, 0, 0)
FIXED_ZIP_TIME = (2026, 11, 30, 0, 0, 0)
SEED = 20261130


# --------------------------------------------------------------------------- helpers
def _normalize_zip(raw: bytes) -> bytes:
    """Reescribe el ZIP con marcas de tiempo fijas para que sea reproducible."""
    src = zipfile.ZipFile(io.BytesIO(raw))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for name in sorted(src.namelist()):
            info = zipfile.ZipInfo(name, date_time=FIXED_ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            dst.writestr(info, src.read(name))
    return out.getvalue()


def save(wb: Workbook, path: Path) -> bytes:
    wb.properties.created = FIXED_DT
    wb.properties.modified = FIXED_DT
    wb.properties.creator = "PianoFlow fixtures (ficticio)"
    wb.properties.lastModifiedBy = "PianoFlow fixtures (ficticio)"
    buf = io.BytesIO()
    wb.save(buf)
    data = _normalize_zip(buf.getvalue())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return data


def book(sheet: str, rows: list[list], *, start_row: int = 1, extra_sheets_before=(), hidden_first=False) -> Workbook:
    """Libro con la hoja `sheet`; `rows` se escribe a partir de `start_row`.
    Un valor None deja la celda vacia; una lista vacia deja una fila en blanco."""
    wb = Workbook()
    ws = wb.active
    first = True
    for name in extra_sheets_before:
        if first:
            ws.title = name
            first = False
        else:
            wb.create_sheet(name)
        wb[name]["A1"] = "Hoja auxiliar ficticia"
    if first:
        ws.title = sheet
    else:
        ws = wb.create_sheet(sheet)
    for i, row in enumerate(rows):
        for j, v in enumerate(row):
            if v is not None:
                ws.cell(row=start_row + i, column=1 + j, value=v)
    return wb


# --------------------------------------------------------------------------- demo_prestamos
V_HEAD = ["operacion_id", "fecha", "sucursal", "importe"]
D28, D29, D30 = date(2026, 11, 28), date(2026, 11, 29), date(2026, 11, 30)

# (celda operacion_id, celda fecha, celda sucursal, celda importe)  -> mezcla deliberada de formatos
VENTAS_OK = [
    ["OP-000001", D28, "Sucursal Demo A", "1.000,50"],        # texto local -> 1000.50
    ["OP-000002", "28/11/2026", "Sucursal Demo A", 2500.27],   # fecha texto d/m/Y, importe nativo
    [" op-000003 ", "2026-11-28", "sucursal  demo a", "300,00"],  # id con espacios/minusculas; ISO
    ["OP-000004", D28, "Sucursal Demo B", 1500],
    ["OP-000005", D29, "Sucursal Demo B", "10.000,10"],
    ["OP-000006", D29, "Sucursal Demo B", 750.75],
    ["OP-000007", D29, "Sucursal Demo C", 200],
    ["OP-000008", "29/11/2026", "Sucursal Demo C", "99,99"],
    ["OP-000009", D30, "Sucursal Demo C", 0.01],
    ["OP-000010", D30, "Sucursal Demo A", 100.1],
    ["OP-000011", D30, "Sucursal Demo B", 500],               # sin turno
    ["OP-000012", D30, "Sucursal Demo C", "250,50"],          # sin turno
]
T_HEAD = ["operacion_id", "canal"]
TURNOS_OK = [
    ["op-000001", "Web"], ["OP-000002", "Web"], ["OP-000003", "Presencial"],
    ["OP-000004", " web "], ["OP-000005", "Presencial"], ["OP-000006", "Telefonico"],
    ["OP-000007", "Web"], ["OP-000008", "Presencial"], ["OP-000009", "Telefonico"],
    ["OP-000010", "Telefonico"],
    ["OP-000099", "Web"],                                       # turno sin venta (lado derecho)
]

# Valores canonicos de las 12 ventas, escritos a mano (independientes del motor).
# (op, fecha ISO, sucursal, importe, canal o None)
CANON = [
    ("OP-000001", "2026-11-28", "SUCURSAL DEMO A", "1000.50", "WEB"),
    ("OP-000002", "2026-11-28", "SUCURSAL DEMO A", "2500.27", "WEB"),
    ("OP-000003", "2026-11-28", "SUCURSAL DEMO A", "300.00", "PRESENCIAL"),
    ("OP-000004", "2026-11-28", "SUCURSAL DEMO B", "1500.00", "WEB"),
    ("OP-000005", "2026-11-29", "SUCURSAL DEMO B", "10000.10", "PRESENCIAL"),
    ("OP-000006", "2026-11-29", "SUCURSAL DEMO B", "750.75", "TELEFONICO"),
    ("OP-000007", "2026-11-29", "SUCURSAL DEMO C", "200.00", "WEB"),
    ("OP-000008", "2026-11-29", "SUCURSAL DEMO C", "99.99", "PRESENCIAL"),
    ("OP-000009", "2026-11-30", "SUCURSAL DEMO C", "0.01", "TELEFONICO"),
    ("OP-000010", "2026-11-30", "SUCURSAL DEMO A", "100.10", "TELEFONICO"),
    ("OP-000011", "2026-11-30", "SUCURSAL DEMO B", "500.00", None),
    ("OP-000012", "2026-11-30", "SUCURSAL DEMO C", "250.50", None),
]

# Resumen esperado, a mano (orden: sucursal asc, canal asc, nulo al final).
#  A/WEB   : 1000.50 + 2500.27 = 3500.77 ; n=2 ; 3500.77/2 = 1750.385 -> half_up 1750.39 (half_even 1750.38)
#  A/PRES  : 300.00 ; A/TEL: 100.10
#  B/PRES  : 10000.10 ; B/TEL: 750.75 ; B/WEB: 1500.00 ; B/(nulo): 500.00
#  C/PRES  : 99.99 ; C/TEL: 0.01 ; C/WEB: 200.00 ; C/(nulo): 250.50
#  Total   : A 3900.87 + B 12750.85 + C 550.50 = 17202.22
EXPECTED_RESUMEN = [
    ["SUCURSAL DEMO A", "PRESENCIAL", 1, "300.00", "300.00"],
    ["SUCURSAL DEMO A", "TELEFONICO", 1, "100.10", "100.10"],
    ["SUCURSAL DEMO A", "WEB", 2, "3500.77", "1750.39"],
    ["SUCURSAL DEMO B", "PRESENCIAL", 1, "10000.10", "10000.10"],
    ["SUCURSAL DEMO B", "TELEFONICO", 1, "750.75", "750.75"],
    ["SUCURSAL DEMO B", "WEB", 1, "1500.00", "1500.00"],
    ["SUCURSAL DEMO B", None, 1, "500.00", "500.00"],
    ["SUCURSAL DEMO C", "PRESENCIAL", 1, "99.99", "99.99"],
    ["SUCURSAL DEMO C", "TELEFONICO", 1, "0.01", "0.01"],
    ["SUCURSAL DEMO C", "WEB", 1, "200.00", "200.00"],
    ["SUCURSAL DEMO C", None, 1, "250.50", "250.50"],
]


def _selfcheck_prestamos() -> None:
    """Verificacion aritmetica independiente (Decimal puro) de los literales de arriba."""
    total = sum(Decimal(c[3]) for c in CANON)
    assert total == Decimal("17202.22"), total
    assert sum(Decimal(r[3]) for r in EXPECTED_RESUMEN) == total
    assert sum(r[2] for r in EXPECTED_RESUMEN) == len(CANON)
    for suc, canal, n, s, avg in EXPECTED_RESUMEN:
        items = [Decimal(c[3]) for c in CANON if c[2] == suc and c[4] == canal]
        assert len(items) == n and sum(items) == Decimal(s), (suc, canal)
        q = Decimal("0.01")
        assert (Decimal(s) / n).quantize(q, ROUND_HALF_UP) == Decimal(avg)
    # half_even difiere en A/WEB: demuestra que el fixture ejercita la politica de redondeo
    assert (Decimal("3500.77") / 2).quantize(Decimal("0.01"), ROUND_HALF_EVEN) == Decimal("1750.38")


def expected_report_json() -> dict:
    return {
        "_nota": "Calculado a mano (ver generate.py y README). Decimales como string; exactos, sin tolerancia.",
        "recipe_id": "demo_prestamos",
        "inputs": {"ventas": "ventas_ok.xlsx", "turnos": "turnos_ok.xlsx"},
        "sheets": {
            "Resumen por sucursal": {
                "headers": ["Sucursal", "Canal", "Cantidad de operaciones", "Importe total", "Importe promedio"],
                "rows": [[r[0], r[1] if r[1] is not None else "Sin dato", r[2], r[3], r[4]] for r in EXPECTED_RESUMEN],
            },
            "Detalle de operaciones": {
                "headers": ["Operación", "Fecha", "Sucursal", "Canal", "Importe"],
                "rows": [[c[0], c[1], c[2], c[4] if c[4] else "Sin dato", c[3]] for c in CANON],
            },
        },
        "totals": {"importe_total": "17202.22", "operaciones": 12},
        "period": {"date_from": "2026-11-28", "date_to": "2026-11-30"},
        "validate_input": {
            "ventas": {"status": "valid", "row_count": 12, "empty_rows_skipped": 0},
            "turnos": {"status": "valid", "row_count": 11, "empty_rows_skipped": 0},
        },
        "run": {
            "status": "succeeded_with_warnings",
            "headline": {"processed": 12, "matched": 10, "unmatched": 2, "duplicates": 0, "excluded": 0,
                         "output_rows": {"Resumen por sucursal": 11, "Detalle de operaciones": 12}},
            "issues": [
                {"code": "UNMATCHED_ROWS", "severity": "warning", "step_id": "relacion", "count": 2,
                 "params": {"side": "left"}},
                {"code": "UNMATCHED_ROWS", "severity": "info", "step_id": "relacion", "count": 1,
                 "params": {"side": "right"}},
            ],
        },
    }


def gen_prestamos() -> dict:
    d = ROOT / "demo_prestamos"
    # ---- caso OK y variantes validas
    save(book("Ventas", [V_HEAD] + VENTAS_OK), d / "ventas_ok.xlsx")
    save(book("Turnos", [T_HEAD] + TURNOS_OK), d / "turnos_ok.xlsx")

    # variantes que deben dar EXACTAMENTE el mismo resultado que ventas_ok:
    # encabezados con otra capitalizacion/espacios, columna extra ignorada, 2 filas en blanco intermedias,
    # y hoja de portada previa (hoja por nombre, no por posicion).
    heads = [" Operacion_ID ", "FECHA", "Sucursal", "  importe", "observaciones_ficticias"]
    rows = [heads]
    for i, r in enumerate(VENTAS_OK):
        if i in (4, 9):
            rows.append([])  # fila totalmente vacia
        rows.append(r + ["nota ficticia"])
    save(book("Ventas", rows, extra_sheets_before=("Portada",)), d / "ventas_variantes_ok.xlsx")

    # ---- adversarios de ventas
    save(book("Ventas", [["operacion_id", "fecha", "sucursal"]] + [r[:3] for r in VENTAS_OK]),
         d / "ventas_falta_columna.xlsx")
    save(book("Ventas", [["operacion_id", "fecha", "sucursal", "monto"]] + VENTAS_OK),
         d / "ventas_columna_renombrada.xlsx")
    save(book("Hoja1", [V_HEAD] + VENTAS_OK), d / "ventas_hoja_incorrecta.xlsx")
    save(book("Ventas", [V_HEAD]), d / "ventas_vacio.xlsx")
    # encabezado en fila 3 (la receta dice fila 1) -> la fila 1 es un titulo, ninguna columna esperada
    save(book("Ventas", [["Ventas ficticias del dia"], [], V_HEAD] + VENTAS_OK), d / "ventas_encabezado_desplazado.xlsx")
    bad = [list(r) for r in VENTAS_OK]
    bad[2][3] = "12abc"          # fila Excel 4: importe no numerico  -> reason=type
    bad[5][3] = "10,255"         # fila Excel 7: 3 decimales          -> reason=scale_exceeded
    bad[7][1] = "2026-13-45"     # fila Excel 9: fecha imposible      -> reason=type (columna fecha)
    save(book("Ventas", [V_HEAD] + bad), d / "ventas_valores_invalidos.xlsx")
    nul = [list(r) for r in VENTAS_OK]
    nul[3][0] = None             # fila Excel 5: operacion_id vacio (allow_null=false)
    save(book("Ventas", [V_HEAD] + nul), d / "ventas_clave_nula.xlsx")

    # ---- turnos con clave duplicada del lado unico (OP-000003 dos veces, canales distintos)
    save(book("Turnos", [T_HEAD] + TURNOS_OK + [["OP-000003", "Web"]]), d / "turnos_duplicados.xlsx")

    # ---- ceros iniciales: ids como texto "000101" deben conservarse; el numero 103 NO equivale a "000103"
    cz_v = [V_HEAD,
            ["000101", D30, "Sucursal Demo A", 100],
            ["000102", D30, "Sucursal Demo A", 200],
            [103, D30, "Sucursal Demo A", 300]]
    cz_t = [T_HEAD, ["000101", "Web"], ["000102", "Web"], ["000103", "Web"]]
    save(book("Ventas", cz_v), d / "ventas_ceros_iniciales.xlsx")
    save(book("Turnos", cz_t), d / "turnos_ceros_iniciales.xlsx")

    # ---- archivos no validos como contenedor
    (d / "archivo_no_xlsx.xlsx").write_text("Esto es texto plano, no un libro de Excel. Dato ficticio.\n", encoding="utf-8")
    good = (d / "ventas_ok.xlsx").read_bytes()
    (d / "ventas_corrupto.xlsx").write_bytes(good[: len(good) // 2])  # ZIP truncado
    for name in ("ventas_macro.xlsm", "ventas_macro_disfrazado.xlsx"):
        _write_macro(good, d / name)

    return {
        # nombre de caso -> expectativa; "inputs" mapea input_id -> archivo (en demo_prestamos/)
        "ventas_variantes_ok": {
            "inputs": {"ventas": "ventas_variantes_ok.xlsx", "turnos": "turnos_ok.xlsx"},
            "validate": {"ventas": {"status": "valid", "row_count": 12, "empty_rows_skipped": 2}},
            "same_report_as": "ok",
        },
        "ventas_falta_columna": {
            "inputs": {"ventas": "ventas_falta_columna.xlsx", "turnos": "turnos_ok.xlsx"},
            "validate": {"ventas": {"status": "invalid", "issues": [
                {"code": "MISSING_COLUMNS", "severity": "blocking", "input_id": "ventas", "params": {"columns": ["importe"]}}]}},
            "run": {"status": "failed", "no_report": True},
        },
        "ventas_columna_renombrada": {   # 'monto' no equivale a 'importe': sin coincidencia aproximada
            "inputs": {"ventas": "ventas_columna_renombrada.xlsx", "turnos": "turnos_ok.xlsx"},
            "validate": {"ventas": {"status": "invalid", "issues": [
                {"code": "MISSING_COLUMNS", "severity": "blocking", "input_id": "ventas", "params": {"columns": ["importe"]}}]}},
            "run": {"status": "failed", "no_report": True},
        },
        "ventas_hoja_incorrecta": {
            "inputs": {"ventas": "ventas_hoja_incorrecta.xlsx", "turnos": "turnos_ok.xlsx"},
            "validate": {"ventas": {"status": "invalid", "issues": [
                {"code": "SHEET_NOT_FOUND", "severity": "blocking", "input_id": "ventas"}]}},
            "run": {"status": "failed", "no_report": True},
        },
        "ventas_vacio": {
            "inputs": {"ventas": "ventas_vacio.xlsx", "turnos": "turnos_ok.xlsx"},
            "validate": {"ventas": {"status": "invalid", "issues": [
                {"code": "EMPTY_FILE", "severity": "blocking", "input_id": "ventas"}]}},
            "run": {"status": "failed", "no_report": True},
        },
        "ventas_encabezado_desplazado": {
            "inputs": {"ventas": "ventas_encabezado_desplazado.xlsx", "turnos": "turnos_ok.xlsx"},
            "validate": {"ventas": {"status": "invalid", "issues": [
                {"code": "HEADER_NOT_FOUND", "severity": "blocking", "input_id": "ventas"}]}},
            "run": {"status": "failed", "no_report": True},
        },
        "ventas_valores_invalidos": {
            "inputs": {"ventas": "ventas_valores_invalidos.xlsx", "turnos": "turnos_ok.xlsx"},
            "validate": {"ventas": {"status": "invalid", "issues": [
                {"code": "INVALID_VALUES", "severity": "blocking", "input_id": "ventas", "column": "importe",
                 "count": 1, "params": {"reason": "type"}},
                {"code": "INVALID_VALUES", "severity": "blocking", "input_id": "ventas", "column": "importe",
                 "count": 1, "params": {"reason": "scale_exceeded"}},
                {"code": "INVALID_VALUES", "severity": "blocking", "input_id": "ventas", "column": "fecha",
                 "count": 1, "params": {"reason": "type"}}]}},
            "run": {"status": "failed", "no_report": True},
        },
        "ventas_clave_nula": {
            "inputs": {"ventas": "ventas_clave_nula.xlsx", "turnos": "turnos_ok.xlsx"},
            "validate": {"ventas": {"status": "invalid", "issues": [
                {"code": "EMPTY_KEY_VALUES", "severity": "blocking", "input_id": "ventas", "column": "operacion_id",
                 "count": 1, "params": {"keys": ["operacion_id"]}}]}},
            "run": {"status": "failed", "no_report": True},
        },
        "archivo_no_xlsx": {
            "inputs": {"ventas": "archivo_no_xlsx.xlsx", "turnos": "turnos_ok.xlsx"},
            "validate": {"ventas": {"status": "invalid", "issues": [
                {"code": "FILE_NOT_XLSX", "severity": "blocking", "input_id": "ventas", "params": {"reason": "not_zip"}}]}},
            "run": {"status": "failed", "no_report": True},
        },
        "ventas_corrupto": {
            "inputs": {"ventas": "ventas_corrupto.xlsx", "turnos": "turnos_ok.xlsx"},
            # ADR-0013: ZIP truncado -> FILE_CORRUPT.
            "validate": {"ventas": {"status": "invalid", "issues": [
                {"code": "FILE_CORRUPT", "severity": "blocking", "input_id": "ventas"}]}},
            "run": {"status": "failed", "no_report": True},
        },
        "ventas_macro": {
            "inputs": {"ventas": "ventas_macro.xlsm", "turnos": "turnos_ok.xlsx"},
            # ADR-0013: FILE_HAS_MACROS.
            "validate": {"ventas": {"status": "invalid", "issues": [
                {"code": "FILE_HAS_MACROS", "severity": "blocking", "input_id": "ventas"}]}},
            "run": {"status": "failed", "no_report": True},
        },
        "ventas_macro_disfrazado": {
            "inputs": {"ventas": "ventas_macro_disfrazado.xlsx", "turnos": "turnos_ok.xlsx"},
            "validate": {"ventas": {"status": "invalid", "issues": [
                {"code": "FILE_HAS_MACROS", "severity": "blocking", "input_id": "ventas"}]}},
            "run": {"status": "failed", "no_report": True},
        },
        # --- casos que EJECUTAN con advertencias
        "turnos_duplicados": {
            "inputs": {"ventas": "ventas_ok.xlsx", "turnos": "turnos_duplicados.xlsx"},
            "validate": {"turnos": {"status": "valid", "row_count": 12}},
            # OP-000003 repetida en turnos -> esas 2 filas no se usan; la venta OP-000003 queda sin canal.
            # Sin coincidencia: OP-000011, OP-000012 (sin turno) + OP-000003 (clave duplicada) = 3; emparejadas = 9.
            # Resumen: A/PRESENCIAL desaparece y A/(nulo) = 300.00 (1 op). Total sigue 17202.22.
            "run": {"status": "succeeded_with_warnings",
                    "headline": {"processed": 12, "matched": 9, "unmatched": 3},
                    "issues": [
                        {"code": "DUPLICATE_KEYS", "severity": "warning", "step_id": "relacion"},
                        {"code": "UNMATCHED_ROWS", "severity": "warning", "step_id": "relacion", "count": 1,
                         "params": {"side": "left", "reason": "duplicate_key"}},
                        {"code": "UNMATCHED_ROWS", "severity": "warning", "step_id": "relacion", "count": 2,
                         "params": {"side": "left"}}],
                    "resumen_rows": [
                        ["SUCURSAL DEMO A", "Sin dato", 1, "300.00", "300.00"],
                    ],
                    "importe_total": "17202.22"},
        },
        "ventas_ceros_iniciales": {
            "inputs": {"ventas": "ventas_ceros_iniciales.xlsx", "turnos": "turnos_ceros_iniciales.xlsx"},
            "validate": {"ventas": {"status": "valid", "row_count": 3}, "turnos": {"status": "valid", "row_count": 3}},
            # "000101"/"000102" (texto) emparejan con el turno; la celda numerica 103 -> "103" != "000103":
            # la receta demo NO usa strip_leading_zeros, asi que queda sin coincidencia (y se informa).
            # Resumen: A/WEB n=2 sum 300.00 avg 150.00 ; A/(nulo) n=1 300.00 avg 300.00. Total 600.00.
            "run": {"status": "succeeded_with_warnings",
                    "headline": {"processed": 3, "matched": 2, "unmatched": 1},
                    "issues": [{"code": "UNMATCHED_ROWS", "severity": "warning", "step_id": "relacion", "count": 1,
                                "params": {"side": "left"}}],
                    "resumen_rows": [
                        ["SUCURSAL DEMO A", "WEB", 2, "300.00", "150.00"],
                        ["SUCURSAL DEMO A", "Sin dato", 1, "300.00", "300.00"],
                    ],
                    "importe_total": "600.00"},
        },
    }


def _write_macro(valid_xlsx: bytes, path: Path) -> None:
    """Libro valido + xl/vbaProject.bin simulado (bytes ficticios, NO es codigo ejecutable)."""
    src = zipfile.ZipFile(io.BytesIO(valid_xlsx))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for name in sorted(src.namelist()):
            data = src.read(name)
            if name == "[Content_Types].xml":
                data = data.replace(
                    b"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
                    b"application/vnd.ms-excel.sheet.macroEnabled.main+xml")
                data = data.replace(b"</Types>",
                                    b'<Default Extension="bin" ContentType="application/vnd.ms-office.vbaProject"/></Types>')
            info = zipfile.ZipInfo(name, date_time=FIXED_ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            dst.writestr(info, data)
        info = zipfile.ZipInfo("xl/vbaProject.bin", date_time=FIXED_ZIP_TIME)
        info.compress_type = zipfile.ZIP_DEFLATED
        dst.writestr(info, b"\xd0\xcf\x11\xe0 FICTICIO - vbaProject simulado, sin codigo")
    path.write_bytes(out.getvalue())


# --------------------------------------------------------------------------- demo_referidos
R_TITLE = ["Registro de referidos (ficticio)"]
R_HEAD = ["registro_id", "documento_ficticio", "fecha_registro", "sucursal"]
REFERIDOS_OK = [
    ["R-0001", "00012345", "01/11/2026", "Sucursal Demo A"],
    ["R-0002", "990.000.001", "02/11/2026", "Sucursal Demo B"],
    ["R-0003", "0000777", "03/11/2026", "Sucursal Demo A"],
    ["R-0004", "990000002", "04/11/2026", "Sucursal Demo C"],
    ["R-0005", "990000003", "05/11/2026", "Sucursal Demo A"],
    ["R-0006", "990000004", "06/11/2026", "Sucursal Demo B"],     # sin alta
    ["R-0007", "9999999", "07/11/2026", "Sucursal Demo C"],      # sin alta
]
A_HEAD = ["Documento", "Fecha de alta"]
ALTAS_OK = [
    ["12345", "10/11/2026"],
    ["990000001", "11/11/2026"],
    ["000777", "2026-11-12"],       # formato ISO, ceros iniciales
    [990000002, "13/11/2026"],       # celda numerica
    ["990000003", "14/11/2026"],
    ["990000055", "15/11/2026"],     # alta sin referido
]

# Esperado a mano (sin duplicados): documentos normalizados 12345, 990000001, 777, 990000002, 990000003, 990000004, 9999999.
# Emparejan R1..R5 (5); sin alta: R6, R7 (2). Alta sin referido: 990000055 (1, lado derecho, info).
# Por sucursal: A = {R1,R3,R5} -> 3 referidos, 3 con alta ; B = {R2,R6} -> 2, 1 ; C = {R4,R7} -> 2, 1.
EXPECTED_REF_RESUMEN = [["SUCURSAL DEMO A", 3, 3], ["SUCURSAL DEMO B", 2, 1], ["SUCURSAL DEMO C", 2, 1]]


def gen_referidos() -> dict:
    d = ROOT / "demo_referidos"
    save(book("Referidos", [R_TITLE, R_HEAD] + REFERIDOS_OK), d / "referidos_ok.xlsx")
    save(book("Altas", [A_HEAD] + ALTAS_OK), d / "altas_ok.xlsx")
    # R-0008 repite el documento de R-0001 con otro formato ("0012345" -> 12345): dedupe keep=first
    dup = REFERIDOS_OK + [["R-0008", "0012345", "08/11/2026", "Sucursal Demo A"]]
    save(book("Referidos", [R_TITLE, R_HEAD] + dup), d / "referidos_duplicados.xlsx")
    # alta repetida del lado unico (1:1): el documento 12345 aparece dos veces
    save(book("Altas", [A_HEAD] + ALTAS_OK + [["0012345", "16/11/2026"]]), d / "altas_duplicadas.xlsx")
    # encabezado en fila 1 (la receta dice fila 2): fila 1 es un titulo -> HEADER_NOT_FOUND
    save(book("Referidos", [R_HEAD] + REFERIDOS_OK), d / "referidos_encabezado_en_fila1.xlsx")
    return {
        "ok": {
            "inputs": {"referidos": "referidos_ok.xlsx", "altas": "altas_ok.xlsx"},
            "validate": {"referidos": {"status": "valid", "row_count": 7}, "altas": {"status": "valid", "row_count": 6}},
            "run": {"status": "succeeded_with_warnings",
                    "headline": {"processed": 7, "matched": 5, "unmatched": 2, "excluded": 0},
                    "issues": [
                        {"code": "UNMATCHED_ROWS", "severity": "warning", "step_id": "cruce", "count": 2, "params": {"side": "left"}},
                        {"code": "UNMATCHED_ROWS", "severity": "info", "step_id": "cruce", "count": 1, "params": {"side": "right"}}],
                    "resumen_rows": EXPECTED_REF_RESUMEN,
                    "detalle_rows": 7},
        },
        "referidos_duplicados": {
            "inputs": {"referidos": "referidos_duplicados.xlsx", "altas": "altas_ok.xlsx"},
            "validate": {"referidos": {"status": "valid", "row_count": 8}},
            # R-0008 se elimina (keep=first conserva R-0001). Resultado = caso ok, pero processed=8, excluded=1.
            "run": {"status": "succeeded_with_warnings",
                    "headline": {"processed": 8, "matched": 5, "unmatched": 2, "excluded": 1},
                    "issues": [
                        {"code": "DUPLICATE_KEYS", "severity": "warning", "step_id": "referidos_unicos"},
                        {"code": "UNMATCHED_ROWS", "severity": "warning", "step_id": "cruce", "count": 2, "params": {"side": "left"}}],
                    "resumen_rows": EXPECTED_REF_RESUMEN,
                    "detalle_rows": 7},
        },
        "altas_duplicadas": {
            "inputs": {"referidos": "referidos_ok.xlsx", "altas": "altas_duplicadas.xlsx"},
            "validate": {"altas": {"status": "valid", "row_count": 7}},
            # Documento 12345 repetido en altas (1:1): esas filas no se usan; R-0001 queda sin alta (reason=duplicate_key).
            # Emparejan R2..R5 (4); sin coincidencia: R1 (duplicate_key), R6, R7 (3).
            # Por sucursal: A: 3 referidos, 2 con alta ; B: 2,1 ; C: 2,1.
            "run": {"status": "succeeded_with_warnings",
                    "headline": {"processed": 7, "matched": 4, "unmatched": 3},
                    "issues": [
                        {"code": "DUPLICATE_KEYS", "severity": "warning", "step_id": "cruce"},
                        {"code": "UNMATCHED_ROWS", "severity": "warning", "step_id": "cruce", "count": 1,
                         "params": {"side": "left", "reason": "duplicate_key"}}],
                    "resumen_rows": [["SUCURSAL DEMO A", 3, 2], ["SUCURSAL DEMO B", 2, 1], ["SUCURSAL DEMO C", 2, 1]],
                    "detalle_rows": 7},
        },
        "referidos_encabezado_en_fila1": {
            "inputs": {"referidos": "referidos_encabezado_en_fila1.xlsx", "altas": "altas_ok.xlsx"},
            "validate": {"referidos": {"status": "invalid", "issues": [
                {"code": "HEADER_NOT_FOUND", "severity": "blocking", "input_id": "referidos"}]}},
            "run": {"status": "failed", "no_report": True},
        },
    }


# --------------------------------------------------------------------------- perf (opcional, fuera del repo)
def gen_perf(n: int, out: Path) -> None:
    rng = random.Random(SEED)  # sembrado
    out.mkdir(parents=True, exist_ok=True)
    sucs = ["Sucursal Demo A", "Sucursal Demo B", "Sucursal Demo C"]
    canales = ["Web", "Presencial", "Telefonico"]
    wv = Workbook(write_only=True)
    sv = wv.create_sheet("Ventas")
    sv.append(V_HEAD)
    wt = Workbook(write_only=True)
    st = wt.create_sheet("Turnos")
    st.append(T_HEAD)
    for i in range(1, n + 1):
        oid = f"OP-{i:06d}"
        sv.append([oid, date(2026, 11, 1 + rng.randrange(30)), rng.choice(sucs), Decimal(rng.randrange(1, 10_000_000)) / 100])
        if rng.random() < 0.95:  # ~5% sin turno
            st.append([oid, rng.choice(canales)])
    for wb, name in ((wv, "ventas_perf.xlsx"), (wt, "turnos_perf.xlsx")):
        wb.properties.created = FIXED_DT
        wb.save(out / name)


# --------------------------------------------------------------------------- demo_consolidado
# Tres exportaciones parciales de ventas que se apilan en orden de carga (archivo_origen "1","2","3").
# Estructura de ventas = demo_prestamos (hoja «Ventas», encabezado fila 1).
CP1 = [
    ["OP-100001", D28, "Sucursal Demo A", "1.000,50"],
    ["OP-100002", "28/11/2026", "Sucursal Demo A", "2.500,25"],
    ["OP-100003", D28, "  sucursal demo b ", 300],        # normalizacion: trim + minusculas + espacios
    ["OP-100004", D28, "Sucursal Demo C", 150],
    ["OP-100005", D28, "Sucursal Demo A", 80],              # sin turno
]
CP2 = [
    ["OP-200001", D29, "Sucursal Demo B", 400],
    ["OP-200002", D29, "Sucursal Demo B", "1.200,00"],
    ["OP-200003", D29, "Sucursal Demo Z", "90,90"],         # sucursal fuera del catalogo -> sin region
    ["OP-200004", D29, "Sucursal Demo C", 60],              # sin turno
    ["OP-200005", D29, "Sucursal Demo A", 500.5],
]
CP3 = [
    ["OP-300001", D30, "Sucursal Demo A", 700],
    ["OP-300002", D30, "Sucursal Demo B", 250.75],
    ["OP-300003", D30, "Sucursal Demo Z", 10.1],            # sin turno y sin region
    ["OP-300004", D30, "Sucursal Demo C", 1000],
    ["OP-300005", D30, "Sucursal Demo C", 45.45],
]
CTURNOS = [
    ["OP-100001", "Web"], ["op-100002", "Presencial"], ["OP-100003", " web "], ["OP-100004", "Telefonico"],
    ["OP-200001", "Presencial"], ["OP-200002", "Web"], ["OP-200003", "Telefonico"], ["OP-200005", "Web"],
    ["OP-300001", "Presencial"], ["OP-300002", "Telefonico"], ["OP-300004", "Web"], ["OP-300005", "Presencial"],
    ["OP-999999", "Web"],   # turno sin venta (lado derecho)
]
CSUC = [["Sucursal Demo A", "Norte"], ["Sucursal Demo B", "Sur"], ["Sucursal Demo C", "Centro"]]

# Canonico, escrito a mano (independiente del motor):
# (op, fecha, sucursal normalizada, region|None, canal|None, importe, parte)
CCANON = [
    ("OP-100001", "2026-11-28", "SUCURSAL DEMO A", "Norte", "WEB", "1000.50", 1),
    ("OP-100002", "2026-11-28", "SUCURSAL DEMO A", "Norte", "PRESENCIAL", "2500.25", 1),
    ("OP-100003", "2026-11-28", "SUCURSAL DEMO B", "Sur", "WEB", "300.00", 1),
    ("OP-100004", "2026-11-28", "SUCURSAL DEMO C", "Centro", "TELEFONICO", "150.00", 1),
    ("OP-100005", "2026-11-28", "SUCURSAL DEMO A", "Norte", None, "80.00", 1),
    ("OP-200001", "2026-11-29", "SUCURSAL DEMO B", "Sur", "PRESENCIAL", "400.00", 2),
    ("OP-200002", "2026-11-29", "SUCURSAL DEMO B", "Sur", "WEB", "1200.00", 2),
    ("OP-200003", "2026-11-29", "SUCURSAL DEMO Z", None, "TELEFONICO", "90.90", 2),
    ("OP-200004", "2026-11-29", "SUCURSAL DEMO C", "Centro", None, "60.00", 2),
    ("OP-200005", "2026-11-29", "SUCURSAL DEMO A", "Norte", "WEB", "500.50", 2),
    ("OP-300001", "2026-11-30", "SUCURSAL DEMO A", "Norte", "PRESENCIAL", "700.00", 3),
    ("OP-300002", "2026-11-30", "SUCURSAL DEMO B", "Sur", "TELEFONICO", "250.75", 3),
    ("OP-300003", "2026-11-30", "SUCURSAL DEMO Z", None, None, "10.10", 3),
    ("OP-300004", "2026-11-30", "SUCURSAL DEMO C", "Centro", "WEB", "1000.00", 3),
    ("OP-300005", "2026-11-30", "SUCURSAL DEMO C", "Centro", "PRESENCIAL", "45.45", 3),
]
# Resumen esperado (region, canal, cantidad, importe), a mano; nulo = "Sin dato", orden region/canal con nulos al final:
#  Norte/PRES : 2500.25 + 700.00 = 3200.25 (n=2) ; Norte/WEB: 1000.50 + 500.50 = 1501.00 (n=2) ; Norte/(nulo): 80.00 (n=1)
#  Sur/PRES   : 400.00 (1) ; Sur/TEL: 250.75 (1) ; Sur/WEB: 300.00 + 1200.00 = 1500.00 (2)
#  Centro/PRES: 45.45 (1) ; Centro/TEL: 150.00 (1) ; Centro/WEB: 1000.00 (1) ; Centro/(nulo): 60.00 (1)
#  (nulo)/TEL : 90.90 (1) ; (nulo)/(nulo): 10.10 (1)
#  Total n = 5 + 4 + 4... = 2+2+1 + 1+1+2 + 1+1+1+1 + 1+1 = 15 ; total importe = 8288.45
CRESUMEN = [
    ["Norte", "PRESENCIAL", 2, "3200.25"], ["Norte", "WEB", 2, "1501.00"], ["Norte", None, 1, "80.00"],
    ["Sur", "PRESENCIAL", 1, "400.00"], ["Sur", "TELEFONICO", 1, "250.75"], ["Sur", "WEB", 2, "1500.00"],
    ["Centro", "PRESENCIAL", 1, "45.45"], ["Centro", "TELEFONICO", 1, "150.00"], ["Centro", "WEB", 1, "1000.00"],
    ["Centro", None, 1, "60.00"],
    [None, "TELEFONICO", 1, "90.90"], [None, None, 1, "10.10"],
]
# Con sucursales_duplicada (B dos veces, regiones distintas): las 4 filas de B (100003, 200001, 200002, 300002)
# quedan sin region. Norte y Centro no cambian.
#  (nulo)/PRES: 400.00 (1) ; (nulo)/TEL: 250.75 + 90.90 = 341.65 (2) ; (nulo)/WEB: 300.00 + 1200.00 = 1500.00 (2) ; (nulo)/(nulo): 10.10 (1)
CRESUMEN_DUP = [r for r in CRESUMEN if r[0] in ("Norte", "Centro")] + [
    [None, "PRESENCIAL", 1, "400.00"], [None, "TELEFONICO", 2, "341.65"], [None, "WEB", 2, "1500.00"], [None, None, 1, "10.10"],
]


def _selfcheck_consolidado() -> None:
    """Verifica con Decimal (sin motor) que los esperados escritos a mano son consistentes entre si."""
    total = sum(Decimal(r[5]) for r in CCANON)
    assert total == Decimal("8288.45"), total
    assert len(CCANON) == len(CP1) + len(CP2) + len(CP3) == 15
    for resumen in (CRESUMEN, CRESUMEN_DUP):
        assert sum(r[2] for r in resumen) == 15
        assert sum(Decimal(r[3]) for r in resumen) == total
    reg = {"SUCURSAL DEMO A": "Norte", "SUCURSAL DEMO B": "Sur", "SUCURSAL DEMO C": "Centro"}
    for resumen, regmap in ((CRESUMEN, reg), (CRESUMEN_DUP, {k: v for k, v in reg.items() if k != "SUCURSAL DEMO B"})):
        agg: dict = {}
        for _, _, suc, region, canal, imp, _ in CCANON:
            assert region == reg.get(suc)
            key = (regmap.get(suc), canal)
            n, t = agg.get(key, (0, Decimal(0)))
            agg[key] = (n + 1, t + Decimal(imp))
        assert {(r[0], r[1]): (r[2], Decimal(r[3])) for r in resumen} == agg
    assert [c[0] for c in CCANON] == sorted(c[0] for c in CCANON)
    assert sum(1 for c in CCANON if c[4] is not None) == 12 and sum(1 for c in CCANON if c[3] is not None) == 13


def _detalle(parts_order):
    """Filas del detalle (ordenadas por operacion_id) con archivo_origen segun el orden de carga."""
    pos = {p: str(i + 1) for i, p in enumerate(parts_order)}
    return sorted(([c[0], c[1], c[2], c[3], c[4], c[5], pos[c[6]]] for c in CCANON if c[6] in pos), key=lambda r: r[0])


def gen_consolidado() -> tuple[dict, dict]:
    d = ROOT / "demo_consolidado"
    for i, rows in enumerate((CP1, CP2, CP3), start=1):
        save(book("Ventas", [V_HEAD] + rows), d / f"ventas_parte{i}.xlsx")
    save(book("Turnos", [T_HEAD] + CTURNOS), d / "turnos.xlsx")
    save(book("Sucursales", [["sucursal", "region"]] + CSUC), d / "sucursales.xlsx")
    save(book("Sucursales", [["sucursal", "region"], CSUC[0], CSUC[1], ["Sucursal Demo B", "Este"], CSUC[2]]),
         d / "sucursales_duplicada.xlsx")
    # falta la columna importe -> toda la entrada multiple queda bloqueada
    save(book("Ventas", [["operacion_id", "fecha", "sucursal"]] + [r[:3] for r in CP2]), d / "ventas_otra_estructura.xlsx")

    P = ["ventas_parte1.xlsx", "ventas_parte2.xlsx", "ventas_parte3.xlsx"]
    base = {"turnos": "turnos.xlsx", "sucursales": "sucursales.xlsx"}
    j1_full = {"left_rows": 15, "matched": 12, "unmatched_left": 3, "unmatched_right": 1}
    j2_full = {"left_rows": 15, "matched": 13, "unmatched_left": 2, "unmatched_right": 0}
    cases = {
        "ok": {
            "inputs": {"ventas": P, **base},
            "validate": {"ventas": {"status": "valid", "row_count": 15}},
            "run": {"status": "succeeded_with_warnings", "processed": 15,
                    "joins": {"rel_turnos": j1_full, "rel_sucursales": j2_full},
                    "issues": [
                        {"code": "UNMATCHED_ROWS", "severity": "warning", "step_id": "rel_turnos", "count": 3, "params": {"side": "left"}},
                        {"code": "UNMATCHED_ROWS", "severity": "warning", "step_id": "rel_sucursales", "count": 2, "params": {"side": "left"}},
                    ]},
        },
        "orden_de_carga_invertido": {
            "inputs": {"ventas": [P[2], P[0], P[1]], **base},
            "note": "misma data, otro orden: archivo_origen sigue el orden de carga (parte3 -> 1, parte1 -> 2, parte2 -> 3)",
            "run": {"status": "succeeded_with_warnings", "parts_order": [3, 1, 2], "processed": 15},
        },
        "un_solo_archivo": {
            "inputs": {"ventas": [P[0]], **base},
            "validate": {"ventas": {"status": "valid", "row_count": 5}},
            "run": {"status": "succeeded_with_warnings", "parts_order": [1], "processed": 5,
                    "joins": {"rel_turnos": {"left_rows": 5, "matched": 4, "unmatched_left": 1, "unmatched_right": 9},
                              "rel_sucursales": {"left_rows": 5, "matched": 5, "unmatched_left": 0, "unmatched_right": 0}}},
        },
        "sucursales_duplicadas": {
            "inputs": {"ventas": P, "turnos": "turnos.xlsx", "sucursales": "sucursales_duplicada.xlsx"},
            "run": {"status": "succeeded_with_warnings", "processed": 15, "resumen": CRESUMEN_DUP,
                    "joins": {"rel_sucursales": {"left_rows": 15, "matched": 9, "unmatched_left": 6}},
                    "issues": [{"code": "DUPLICATE_KEYS", "severity": "warning", "step_id": "rel_sucursales"}]},
        },
        "estructura_distinta": {
            "inputs": {"ventas": [P[0], "ventas_otra_estructura.xlsx", P[2]], **base},
            "validate": {"ventas": {"status": "invalid", "issues": [
                {"code": "MISSING_COLUMNS", "severity": "blocking", "input_id": "ventas", "params": {"columns": ["importe"]}}]}},
            "run": {"status": "failed", "no_report": True},
        },
        "demasiados_archivos": {
            "inputs": {"ventas": [P[0]] * 11, **base},
            "validate": {"ventas": {"status": "invalid", "issues": [
                {"code": "TOO_MANY_FILES", "severity": "blocking", "input_id": "ventas"}]}},
            "run": {"status": "failed", "no_report": True},
        },
    }
    expected = {
        "_comment": "Calculado a mano (ver comentarios de generate.py, bloque demo_consolidado). PENDIENTE_VALIDACION_FUNCIONAL: ficticio.",
        "inputs": {"ventas": P, **base},
        "sheets": {
            "Resumen por región": {"rows": CRESUMEN},
            "Detalle de operaciones": {
                "headers": ["operacion_id", "fecha", "sucursal", "region", "canal", "importe", "archivo_origen"],
                "rows": _detalle([1, 2, 3])},
        },
        "totals": {"importe_total": "8288.45", "operaciones": 15, "filas_por_parte": [5, 5, 5]},
        "detalle_by_order": {"3,1,2": _detalle([3, 1, 2]), "1": _detalle([1])},
        "joins": {"rel_turnos": j1_full, "rel_sucursales": j2_full},
    }
    return cases, expected


# --------------------------------------------------------------------------- demo_claves (ADR-0016)
# Stock ficticio (cuil, producto, importe como texto local) y bajas ficticias (documento sin guiones).
# Prefijo 99 = ficticio. Esperados escritos A MANO; _selfcheck_claves() los contrasta con una
# implementacion ingenua e independiente del motor (diccionarios + str.replace).
CL_STOCK = [
    ["99-12345678-1", "Seguro de Vida", "100,00"],      # S1 baja limpia
    [" 99-12345679-2 ", "Póliza Médica", "250,50"],     # S2 espacios alrededor
    ["99.12345680.3", "Seguro de Hogar", "75,25"],      # S3 con puntos
    ["99-12345681-4", "Seguro de Vida", "1.300,00"],    # S4 baja duplicada (2 filas)
    ["99-12345682-5", "Cobertura Ñandú", "120,10"],     # S5 sin baja
    [None, "Seguro de Vida", "50,00"],                  # S6 CUIL vacio
    ["99-12345683-6 ", "Póliza Médica", "80,00"],       # S7 baja con espacios
    ["99-12345684-7", "Seguro de Hogar", "60,60"],      # S8 baja con ceros a la izquierda (no empareja)
    ["S/D", "Seguro de Vida", "10,05"],                 # S9 sin digitos (digits_only lo vacia)
]
CL_BAJAS = [  # Nro Documento, Motivo baja, Producto
    ["99123456781", "fallecimiento", "Seguro de Vida"],             # B1 -> S1
    ["99123456792", "BAJA VOLUNTARIA", "Póliza Médica"],            # B2 -> S2
    ["99123456803", "cese de cobertura", "Seguro de Vida"],         # B3 -> S3 (en C el producto difiere)
    ["99123456814", "mora", "Seguro de Vida"],                      # B4 duplicada
    ["99123456814", "Mora", "Seguro de Vida"],                      # B5 duplicada
    [" 99123456836 ", "FALLECIMIENTO POR ACCIDENTE", "Póliza Médica"],  # B6 -> S7 solo si se limpia espacios
    ["0099123456847", "baja voluntaria", "Seguro de Hogar"],        # B7 ceros: no empareja con S8
    ["99123456899", "fallecimiento", "Seguro de Vida"],             # B8 baja sin stock
]
CL_TOTAL = "2046.50"  # 100+250.50+75.25+1300+120.10+50+80+60.60+10.05 (suma a mano)

# Esperados por receta (a mano). Filas del detalle en el orden del stock.
_SD = "Sin dato"
CL_EXPECTED = {
    "A": {  # compare remove_chars "-. "
        "join": {"left_rows": 9, "right_rows": 8, "output_rows": 9, "matched": 4, "unmatched_left": 5,
                 "unmatched_right": 2, "null_key_rows": 1, "duplicates_excluded": 2},
        "issues": {"EMPTY_KEY_VALUES/left": 1, "UNMATCHED_ROWS/left": 4, "UNMATCHED_ROWS/right": 2,
                   "DUPLICATE_KEYS": 2, "UNMATCHED_ROWS/duplicate_key": 1},
        "headers": ["CUIL", "Producto", "Importe", "Motivo baja"],
        "rows": [
            ["99-12345678-1", "Seguro de Vida", "100.00", "fallecimiento"],
            [" 99-12345679-2 ", "Póliza Médica", "250.50", "BAJA VOLUNTARIA"],
            ["99.12345680.3", "Seguro de Hogar", "75.25", "cese de cobertura"],
            ["99-12345681-4", "Seguro de Vida", "1300.00", _SD],
            ["99-12345682-5", "Cobertura Ñandú", "120.10", _SD],
            [_SD, "Seguro de Vida", "50.00", _SD],
            ["99-12345683-6 ", "Póliza Médica", "80.00", "FALLECIMIENTO POR ACCIDENTE"],
            ["99-12345684-7", "Seguro de Hogar", "60.60", _SD],
            ["S/D", "Seguro de Vida", "10.05", _SD],
        ],
    },
    "B": {  # normalize antes (digits_only into cuil_limpio) y despues (upper+strip_accents / capitalize)
        "join": {"left_rows": 9, "right_rows": 8, "output_rows": 9, "matched": 3, "unmatched_left": 6,
                 "unmatched_right": 3, "null_key_rows": 2, "duplicates_excluded": 2},
        "issues": {"EMPTY_KEY_VALUES/left": 2, "UNMATCHED_ROWS/left": 4, "UNMATCHED_ROWS/right": 3,
                   "DUPLICATE_KEYS": 2, "UNMATCHED_ROWS/duplicate_key": 1},
        "emptied": {"column": "cuil_limpio", "count": 1},
        "headers": ["CUIL", "CUIL limpio", "Producto", "Importe", "Motivo baja"],
        "rows": [
            ["99-12345678-1", "99123456781", "SEGURO DE VIDA", "100.00", "Fallecimiento"],
            [" 99-12345679-2 ", "99123456792", "POLIZA MEDICA", "250.50", "Baja Voluntaria"],
            ["99.12345680.3", "99123456803", "SEGURO DE HOGAR", "75.25", "Cese De Cobertura"],
            ["99-12345681-4", "99123456814", "SEGURO DE VIDA", "1300.00", _SD],
            ["99-12345682-5", "99123456825", "COBERTURA ÑANDU", "120.10", _SD],
            [_SD, _SD, "SEGURO DE VIDA", "50.00", _SD],
            ["99-12345683-6 ", "99123456836", "POLIZA MEDICA", "80.00", _SD],
            ["99-12345684-7", "99123456847", "SEGURO DE HOGAR", "60.60", _SD],
            ["S/D", _SD, "SEGURO DE VIDA", "10.05", _SD],  # "" tras digits_only -> siempre null (recipe-spec §3.3) -> null_label
        ],
    },
    "C": {  # clave compuesta mixta: ["producto", par cuil<->nro_documento con compare]
        "join": {"left_rows": 9, "right_rows": 8, "output_rows": 9, "matched": 3, "unmatched_left": 6,
                 "unmatched_right": 3, "null_key_rows": 1, "duplicates_excluded": 2},
        "issues": {"EMPTY_KEY_VALUES/left": 1, "UNMATCHED_ROWS/left": 5, "UNMATCHED_ROWS/right": 3,
                   "DUPLICATE_KEYS": 2, "UNMATCHED_ROWS/duplicate_key": 1},
        "headers": ["CUIL", "Producto", "Importe", "Motivo baja"],
        "rows": [
            ["99-12345678-1", "Seguro de Vida", "100.00", "fallecimiento"],
            [" 99-12345679-2 ", "Póliza Médica", "250.50", "BAJA VOLUNTARIA"],
            ["99.12345680.3", "Seguro de Hogar", "75.25", _SD],   # producto de la baja difiere
            ["99-12345681-4", "Seguro de Vida", "1300.00", _SD],
            ["99-12345682-5", "Cobertura Ñandú", "120.10", _SD],
            [_SD, "Seguro de Vida", "50.00", _SD],
            ["99-12345683-6 ", "Póliza Médica", "80.00", "FALLECIMIENTO POR ACCIDENTE"],
            ["99-12345684-7", "Seguro de Hogar", "60.60", _SD],
            ["S/D", "Seguro de Vida", "10.05", _SD],
        ],
    },
}


def _selfcheck_claves() -> None:
    """Recalcula con codigo ingenuo (sin motor) y exige coincidencia con CL_EXPECTED."""
    assert sum(Decimal(r[2].replace(".", "").replace(",", ".")) for r in CL_STOCK) == Decimal(CL_TOTAL)

    def strip_cmp(v):
        return None if v is None else v.replace("-", "").replace(".", "").replace(" ", "")

    def digits(v):
        return None if v is None else "".join(c for c in v if c in "0123456789")

    def naive(lkey, rkey):
        lk = [lkey(r) for r in CL_STOCK]
        rk = [rkey(r) for r in CL_BAJAS]
        cnt: dict = {}
        for k in rk:
            cnt[k] = cnt.get(k, 0) + 1
        null_l = sum(1 for k in lk if k is None or (isinstance(k, tuple) and None in k) or k == "")
        dup_rows = sum(c for k, c in cnt.items() if c > 1)
        usable = {k for k, c in cnt.items() if c == 1}
        matched = sum(1 for k in lk if k in usable and k not in ("", None))
        used = {k for k in lk if k in usable}
        unmatched_r = sum(1 for k in rk if cnt[k] == 1 and k not in used)
        return {"matched": matched, "unmatched_left": len(lk) - matched,  # convencion del motor: incluye claves vacias "unmatched_right": unmatched_r,
                "null_key_rows": null_l, "duplicates_excluded": dup_rows}

    got = {
        "A": naive(lambda r: strip_cmp(r[0]) or None, lambda r: strip_cmp(r[0])),
        "B": naive(lambda r: digits(r[0]) or None, lambda r: r[0]),
        "C": naive(lambda r: (r[1], strip_cmp(r[0]) or None), lambda r: (r[2], strip_cmp(r[0]))),
    }
    for k, g in got.items():
        for f, v in g.items():
            assert CL_EXPECTED[k]["join"][f] == v, ("claves selfcheck", k, f, CL_EXPECTED[k]["join"][f], v)
        j = CL_EXPECTED[k]["join"]
        assert j["matched"] + j["unmatched_left"] == 9 and j["null_key_rows"] <= j["unmatched_left"]
        assert j["matched"] + j["unmatched_right"] + j["duplicates_excluded"] == 8
        assert len(CL_EXPECTED[k]["rows"]) == 9


def _cl_inputs(with_bajas_producto: bool) -> list[dict]:
    bajas_cols = [
        {"name": "nro_documento", "header": "Nro Documento", "type": "string", "required": True},
        {"name": "motivo_baja", "header": "Motivo baja", "type": "string", "required": True},
    ]
    if with_bajas_producto:
        bajas_cols.append({"name": "producto", "header": "Producto", "type": "string", "required": True})
    return [
        {"id": "stock", "label": "Stock de seguros (ejemplo)", "help": "Hoja «Stock», títulos en la fila 1. Datos ficticios.",
         "required": True, "formats": ["xlsx"], "sheet": "Stock", "header_row": 1,
         "columns": [
             {"name": "cuil", "header": "CUIL", "type": "string", "required": True},
             {"name": "producto", "header": "Producto", "type": "string", "required": True},
             {"name": "importe", "header": "Importe", "type": "decimal", "scale": 2, "decimal_separator": ",",
              "thousands_separator": ".", "required": True, "allow_null": False}]},
        {"id": "bajas", "label": "Bajas (ejemplo)", "help": "Hoja «Bajas», títulos en la fila 1. Datos ficticios.",
         "required": True, "formats": ["xlsx"], "sheet": "Bajas", "header_row": 1, "columns": bajas_cols},
    ]


def _cl_recipe(rid: str, name: str, steps: list[dict], dataset: str, cols: list[tuple], bajas_producto=False) -> dict:
    return {
        "schema_version": "1.0", "recipe_id": rid, "version": 1, "display_name": name,
        "description": "Prueba de ADR-0016 con datos ficticios.", "sector": "demo_comercial",
        "functional_validation": {"status": "pending", "note": "PENDIENTE_VALIDACIÓN_FUNCIONAL: ficticio."},
        "numeric": {"rounding": "half_up"},
        "inputs": _cl_inputs(bajas_producto), "steps": steps,
        "outputs": {"file_basename": rid, "null_label": _SD, "sheets": [{
            "dataset": dataset, "sheet_name": "Detalle",
            "columns": [{"source": s, "header": h, **({"number_format": nf} if nf else {})} for s, h, nf in cols]}]},
        "summary": {"processed_input": "stock", "match_steps": ["cruce"]},
    }


_CL_JOIN = {"id": "cruce", "op": "join", "label": "Cruce con bajas", "left": "stock", "right": "bajas",
            "how": "left", "cardinality": "N:1", "on_unmatched": "report", "on_duplicate_key": "report"}
_CL_COLS = [("cuil", "CUIL", "@"), ("producto", "Producto", None), ("importe", "Importe", "#,##0.00"),
            ("motivo_baja", "Motivo baja", None)]
_RM = {"fn": "remove_chars", "chars": "-. "}


def gen_claves() -> None:
    d = ROOT / "demo_claves"
    save(book("Stock", [["CUIL", "Producto", "Importe"], *CL_STOCK]), d / "stock.xlsx")
    save(book("Bajas", [["Nro Documento", "Motivo baja", "Producto"], *CL_BAJAS]), d / "bajas.xlsx")
    a = _cl_recipe("claves_a_compare", "Claves A: comparar sin alterar (demo)",
                   [{**_CL_JOIN, "on": [{"left": "cuil", "right": "nro_documento", "compare": [_RM]}]}],
                   "cruce", _CL_COLS)
    b = _cl_recipe("claves_b_normalize", "Claves B: limpiar antes y después (demo)", [
        {"id": "limpiar_cuil", "op": "normalize", "label": "Limpiar CUIL", "input": "stock",
         "columns": {"cuil": ["digits_only"]}, "into": {"cuil": "cuil_limpio"}},
        {**_CL_JOIN, "left": "limpiar_cuil", "on": [{"left": "cuil_limpio", "right": "nro_documento"}]},
        {"id": "final", "op": "normalize", "label": "Limpiar salida", "input": "cruce",
         "columns": {"producto": ["upper", "strip_accents"], "motivo_baja": ["capitalize"]}},
    ], "final", [("cuil", "CUIL", "@"), ("cuil_limpio", "CUIL limpio", "@"), ("producto", "Producto", None),
                 ("importe", "Importe", "#,##0.00"), ("motivo_baja", "Motivo baja", None)])
    c = _cl_recipe("claves_c_compuesta", "Claves C: compuesta mixta (demo)",
                   [{**_CL_JOIN, "on": ["producto", {"left": "cuil", "right": "nro_documento", "compare": [_RM]}]}],
                   "cruce", _CL_COLS, bajas_producto=True)
    e = _cl_recipe("claves_error_tipos", "Claves error: tipos distintos (demo)",
                   [{**_CL_JOIN, "on": [{"left": "importe", "right": "nro_documento"}]}], "cruce", _CL_COLS)
    for n, r in (("a", a), ("b", b), ("c", c), ("error_tipos", e)):
        (d / f"recipe_{n}.json").write_text(json.dumps(r, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    exp = {"_comment": "Calculado a mano (generate.py, bloque demo_claves). PENDIENTE_VALIDACION_FUNCIONAL: ficticio.",
           "stock_total": CL_TOTAL, "stock_cuil_original": [r[0] for r in CL_STOCK], **CL_EXPECTED}
    (d / "expected_claves.json").write_text(json.dumps(exp, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--perf-rows", type=int, default=0)
    ap.add_argument("--perf-dir", type=Path, default=None)
    args = ap.parse_args()

    _selfcheck_prestamos()
    _selfcheck_consolidado()
    _selfcheck_claves()
    p_cases = gen_prestamos()
    r_cases = gen_referidos()
    (ROOT / "demo_prestamos" / "expected_report.json").write_text(
        json.dumps(expected_report_json(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (ROOT / "demo_prestamos" / "cases.json").write_text(
        json.dumps(p_cases, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (ROOT / "demo_referidos" / "cases.json").write_text(
        json.dumps(r_cases, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    c_cases, c_expected = gen_consolidado()
    (ROOT / "demo_consolidado" / "cases.json").write_text(
        json.dumps(c_cases, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (ROOT / "demo_consolidado" / "expected_consolidado.json").write_text(
        json.dumps(c_expected, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    gen_claves()
    if args.perf_rows:
        if args.perf_dir is None:
            ap.error("--perf-dir es obligatorio con --perf-rows (usar un directorio fuera del repo)")
        gen_perf(args.perf_rows, args.perf_dir)
    print("Fixtures generados en", ROOT)


if __name__ == "__main__":
    main()
