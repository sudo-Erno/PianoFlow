"""Genera recipes/examples/estadisticas_consumo.json (ADR-0018).

Reglas deducidas de Estadisticas_Dummy.xlsx (planilla ficticia de Consumo) y verificadas contra sus hojas.
Todas quedan PENDIENTE_VALIDACIÓN_FUNCIONAL hasta que el sector las confirme.
"""
from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
OUT = REPO / "recipes" / "examples" / "estadisticas_consumo.json"


def col(name, header, type_, **kw):
    c = {"name": name, "header": header, "type": type_, "required": True, "allow_null": False}
    if type_ == "decimal":
        c |= {"decimal_separator": ",", "thousands_separator": "."}
    if type_ == "date":
        c |= {"date_formats": ["%d/%m/%Y", "%Y-%m-%d"]}
    if type_ == "string":
        c |= {"normalize": ["trim", "collapse_whitespace"]}
    return c | kw


C = lambda c: {"column": c}  # noqa: E731
V = lambda v: {"value": v}  # noqa: E731


def div(a, b):
    return {"op": "div", "args": [a, b]}


def calc(id_, input_, column, expr, scale, label):
    return {"id": id_, "op": "calculate", "label": label, "input": input_, "column": column, "type": "decimal",
            "scale": scale, "expr": expr}


def join(id_, label, left, right, lk, rk, card, how="left", right_columns=None):
    s = {"id": id_, "op": "join", "label": label, "left": left, "right": right,
         "on": [lk if isinstance(lk, dict) or lk == rk else {"left": lk, "right": rk}], "how": how, "cardinality": card,
         "on_unmatched": "report", "on_duplicate_key": "report"}
    if right_columns:
        s["right_columns"] = right_columns
    return s


CIERRE = ["canal", "recursos", "prestamos", "venta_bruta", "venta_neta", "part_neta", "plazo_promedio",
          "tasa_promedio"]
SUC_KEY = {"left": "sucursal", "right": "sucursal_sac", "compare": ["trim", "upper", "strip_accents"]}

inputs = [
    {
        "id": "cichero", "label": "Ventas de Cichero",
        "help": "Exportación de préstamos de Cichero. Hoja «CICHERO», títulos en la fila 1.",
        "example_filename": "cichero_2026-11-30.xlsx", "required": True, "formats": ["xlsx"],
        "sheet": "CICHERO", "header_row": 1, "period_column": "fec_alta",
        "columns": [
            col("cuit", "CUIT", "string"),
            col("fec_alta", "FEC.ALTA", "date"),
            col("cap_otorgado", "CAP.OTORGADO", "decimal", scale=2),
            col("imp_retenido", "IMP.RETENIDO", "decimal", scale=2),
            col("plazo", "CT.", "integer"),
            col("tasa_nominal", "TASA NOM.", "decimal", scale=4),
            col("canal", "CANAL", "string"),
        ],
    },
    {
        "id": "sac", "label": "Turnos de SAC",
        "help": "Exportación de turnos de SAC. Hoja «SAC», títulos en la fila 1.",
        "example_filename": "sac_2026-11-30.xlsx", "required": True, "formats": ["xlsx"],
        "sheet": "SAC", "header_row": 1,
        "columns": [
            col("cuil", "CUIL", "string"),
            col("sucursal_sac", "SUCURSAL", "string"),
            col("usuario_alta", "USUARIO ALTA", "string"),
        ],
    },
    {
        "id": "sucursales", "label": "Planilla de sucursales (la completa el operador)",
        "help": "Una fila por sucursal, en el orden en que deben salir los informes. Hoja «Sucursales». "
                "Los días hábiles se repiten en cada fila.",
        "example_filename": "planilla_sucursales_2026-11.xlsx", "required": True, "formats": ["xlsx"],
        "sheet": "Sucursales", "header_row": 1,
        "columns": [
            col("sucursal", "Sucursal", "string"),
            col("presupuesto", "Presupuesto", "decimal", scale=2),
            col("dias_mes", "Días hábiles del mes", "integer"),
            col("dias_transcurridos", "Días hábiles transcurridos", "integer"),
            col("dias_restantes", "Días hábiles restantes", "integer"),
            col("logeo_lua", "Logeo Recursos LUA", "integer"),
            col("atenciones_exitosas", "Atenciones Exitosas", "integer"),
            col("atenciones_espera", "Atenciones en Espera", "integer"),
            col("tiempo_espera", "Tiempo en Espera", "integer"),
        ],
    },
]

steps = [
    join("cruce", "Cruce Cichero con SAC por CUIT/CUIL", "cichero", "sac",
         {"left": "cuit", "right": "cuil", "compare": ["digits_only"]}, None, "N:1"),
    calc("con_neta", "cruce", "venta_neta", {"op": "sub", "args": [C("cap_otorgado"), C("imp_retenido")]}, 2,
         "Venta neta = capital otorgado − importe retenido"),
    {"id": "con_uno", "op": "constant", "label": "Columna auxiliar para cruzar con totales", "input": "con_neta",
     "column": "uno", "type": "integer", "value": 1},
    # ---- Ventas por CPJ (mes a la fecha, por sucursal)
    {"id": "cpj_suc", "op": "aggregate", "label": "Ventas del mes por sucursal", "input": "con_uno",
     "group_by": ["sucursal_sac"],
     "measures": [{"fn": "count", "as": "prestamos"}, {"fn": "sum", "field": "cap_otorgado", "as": "venta_bruta"},
                  {"fn": "sum", "field": "venta_neta", "as": "venta_neta"},
                  {"fn": "sum", "field": "plazo", "as": "suma_plazo"}]},
    {"id": "cpj_tot", "op": "aggregate", "label": "Totales del mes", "input": "con_uno", "group_by": ["uno"],
     "measures": [{"fn": "count", "as": "total_prestamos"},
                  {"fn": "sum", "field": "cap_otorgado", "as": "total_bruta"}]},
    join("cpj_base", "Sucursales de la planilla con sus ventas", "sucursales", "cpj_suc", SUC_KEY, None, "1:1"),
    {"id": "cpj_ceros", "op": "fill_null", "label": "Sucursal sin ventas = 0", "input": "cpj_base",
     "values": {"prestamos": 0, "venta_bruta": "0", "venta_neta": "0", "suma_plazo": 0}},
    {"id": "cpj_uno", "op": "constant", "label": "Columna auxiliar", "input": "cpj_ceros", "column": "uno",
     "type": "integer", "value": 1},
    join("cpj_con_tot", "Agrega totales del mes", "cpj_uno", "cpj_tot", "uno", "uno", "N:1"),
    calc("cpj_c1", "cpj_con_tot", "part_bruta", div(C("venta_bruta"), C("total_bruta")), 4,
         "Participación en ventas brutas totales"),
    calc("cpj_c2", "cpj_c1", "proyectado",
         {"op": "mul", "args": [div(C("venta_bruta"), C("dias_transcurridos")), C("dias_mes")]}, 2,
         "Proyectado = bruta / días transcurridos × días del mes"),
    calc("cpj_c3", "cpj_c2", "cumplimiento", div(C("venta_bruta"), C("presupuesto")), 4, "Cumplimiento"),
    calc("cpj_c4", "cpj_c3", "cumplimiento_proy", div(C("proyectado"), C("presupuesto")), 4,
         "Cumplimiento proyectado"),
    calc("cpj_c5", "cpj_c4", "part_prestamos", div(C("prestamos"), C("total_prestamos")), 4,
         "Participación en préstamos"),
    calc("cpj_c6", "cpj_c5", "venta_diaria", div(C("venta_bruta"), C("dias_transcurridos")), 2,
         "Venta diaria promedio"),
    calc("cpj_c7", "cpj_c6", "venta_diaria_obj",
         div({"op": "sub", "args": [C("presupuesto"), C("venta_bruta")]}, C("dias_restantes")), 2,
         "Venta diaria para alcanzar el presupuesto"),
    calc("cpj_c8", "cpj_c7", "prestamo_promedio", div(C("venta_bruta"), C("prestamos")), 2, "Préstamo promedio"),
    calc("cpj_final", "cpj_c8", "plazo_promedio", div(C("suma_plazo"), C("prestamos")), 2, "Plazo promedio"),
    # ---- Día del informe = última FEC.ALTA
    {"id": "dia", "op": "aggregate", "label": "Día del informe (última fecha de alta)", "input": "con_uno",
     "group_by": ["uno"], "measures": [{"fn": "max", "field": "fec_alta", "as": "fecha_dia"}]},
    join("con_dia", "Agrega el día del informe", "con_uno", "dia", "uno", "uno", "N:1"),
    {"id": "hoy", "op": "filter", "label": "Solo altas del día del informe", "input": "con_dia", "match": "all",
     "conditions": [{"column": "fec_alta", "op": "eq", "value_column": "fecha_dia"}],
     "reason": "no son del día del informe (se usan solo en «Ventas por CPJ»)"},
    # ---- Foto Mediodía (día, por sucursal)
    {"id": "foto_suc", "op": "aggregate", "label": "Ventas del día por sucursal", "input": "hoy",
     "group_by": ["sucursal_sac"],
     "measures": [{"fn": "count", "as": "prestamos_dia"}, {"fn": "sum", "field": "cap_otorgado", "as": "bruta_dia"}]},
    join("foto_base", "Sucursales de la planilla con ventas del día", "sucursales", "foto_suc", SUC_KEY, None, "1:1"),
    {"id": "foto_final", "op": "fill_null", "label": "Sucursal sin ventas en el día = 0", "input": "foto_base",
     "values": {"prestamos_dia": 0, "bruta_dia": "0"}},
    # ---- Cierre del Día (día, por canal + TOTAL)
    {"id": "canales", "op": "aggregate", "label": "Canales del mes", "input": "con_uno", "group_by": ["canal"],
     "measures": [{"fn": "count", "as": "prestamos_mes"}]},
    {"id": "recursos_unicos", "op": "deduplicate", "label": "Un registro por canal y usuario", "input": "hoy",
     "keys": ["canal", "usuario_alta"], "keep": "first", "report": "info"},
    {"id": "cierre_rec", "op": "aggregate", "label": "Recursos por canal", "input": "recursos_unicos",
     "group_by": ["canal"], "measures": [{"fn": "count", "as": "recursos"}]},
    {"id": "cierre_dia", "op": "aggregate", "label": "Ventas del día por canal", "input": "hoy", "group_by": ["canal"],
     "measures": [{"fn": "count", "as": "prestamos"}, {"fn": "sum", "field": "cap_otorgado", "as": "venta_bruta"},
                  {"fn": "sum", "field": "venta_neta", "as": "venta_neta"},
                  {"fn": "sum", "field": "plazo", "as": "suma_plazo"},
                  {"fn": "sum", "field": "tasa_nominal", "as": "suma_tasa"}]},
    calc("cierre_c1", "cierre_dia", "part_neta", div(C("venta_neta"), C("venta_bruta")), 4,
         "Participación neta de renovaciones"),
    calc("cierre_c2", "cierre_c1", "plazo_promedio", div(C("suma_plazo"), C("prestamos")), 2, "Plazo promedio"),
    calc("cierre_c3", "cierre_c2", "tasa_promedio", div(C("suma_tasa"), C("prestamos")), 4, "Tasa promedio"),
    join("cierre_j1", "Canales con ventas del día", "canales", "cierre_c3", "canal", "canal", "1:1"),
    join("cierre_j2", "Agrega recursos", "cierre_j1", "cierre_rec", "canal", "canal", "1:1"),
    {"id": "cierre_ceros", "op": "fill_null", "label": "Canal sin ventas en el día = 0", "input": "cierre_j2",
     "values": {"prestamos": 0, "venta_bruta": "0", "venta_neta": "0", "suma_plazo": 0, "suma_tasa": "0",
                "recursos": 0, "part_neta": "0", "plazo_promedio": "0", "tasa_promedio": "0"}},
    {"id": "cierre_tot", "op": "aggregate", "label": "Total del día", "input": "cierre_ceros", "group_by": [],
     "measures": [{"fn": "sum", "field": f, "as": f}
                  for f in ("recursos", "prestamos", "venta_bruta", "venta_neta", "suma_plazo", "suma_tasa")]},
    calc("cierre_t1", "cierre_tot", "part_neta", div(C("venta_neta"), C("venta_bruta")), 4, "Total: participación"),
    calc("cierre_t2", "cierre_t1", "plazo_promedio", div(C("suma_plazo"), C("prestamos")), 2, "Total: plazo"),
    calc("cierre_t3", "cierre_t2", "tasa_promedio", div(C("suma_tasa"), C("prestamos")), 4, "Total: tasa"),
    {"id": "cierre_t4", "op": "constant", "label": "Fila «TOTAL»", "input": "cierre_t3", "column": "canal",
     "type": "string", "value": "TOTAL"},
    {"id": "cierre_tot_o", "op": "select", "label": "Columnas del total", "input": "cierre_t4", "columns": CIERRE},
    {"id": "cierre_canales", "op": "select", "label": "Columnas por canal", "input": "cierre_ceros", "columns": CIERRE},
    {"id": "cierre_final", "op": "union", "label": "TOTAL arriba y luego cada canal",
     "inputs": ["cierre_tot_o", "cierre_canales"]},
]

M, P, N, D = "#,##0", "0.00%", "#,##0", "#,##0.00"
outputs = {
    "file_basename": "estadisticas_consumo", "null_label": "Sin dato",
    "sheets": [
        {"dataset": "cpj_final", "sheet_name": "Ventas por CPJ", "columns": [
            {"source": "sucursal", "header": "Sucursal"},
            {"source": "presupuesto", "header": "Presupuesto", "number_format": M},
            {"source": "venta_bruta", "header": "Ventas Brutas", "number_format": M},
            {"source": "venta_neta", "header": "Ventas Netas", "number_format": M},
            {"source": "part_bruta", "header": "Participación en Vtas Brutas Totales", "number_format": P},
            {"source": "proyectado", "header": "Proyectado", "number_format": M},
            {"source": "cumplimiento", "header": "Cumplimiento", "number_format": P},
            {"source": "cumplimiento_proy", "header": "Cumplimiento Proyectado", "number_format": P},
            {"source": "prestamos", "header": "Cantidad de Préstamos", "number_format": N},
            {"source": "part_prestamos", "header": "Participación en Pmos.", "number_format": P},
            {"source": "venta_diaria", "header": "Venta diaria promedio", "number_format": M},
            {"source": "venta_diaria_obj", "header": "Venta diaria promedio para alcanzar el presupuesto",
             "number_format": M},
            {"source": "prestamo_promedio", "header": "Préstamo Promedio", "number_format": M},
            {"source": "plazo_promedio", "header": "Plazo Promedio", "number_format": "0.00"},
        ]},
        {"dataset": "foto_final", "sheet_name": "Foto Mediodía", "columns": [
            {"source": "sucursal", "header": "Sucursal"},
            {"source": "prestamos_dia", "header": "Pmos", "number_format": N},
            {"source": "bruta_dia", "header": "Vta Bruta", "number_format": M},
            {"source": "logeo_lua", "header": "Logeo Recursos LUA - Q", "number_format": N},
            {"source": "atenciones_exitosas", "header": "Atenciones Exitosas", "number_format": N},
            {"source": "atenciones_espera", "header": "Atenciones en Espera", "number_format": N},
            {"source": "tiempo_espera", "header": "Tiempo en Espera", "number_format": N},
        ]},
        {"dataset": "cierre_final", "sheet_name": "Cierre del Día", "columns": [
            {"source": "canal", "header": "VENTA DEL DIA"},
            {"source": "recursos", "header": "RECURSOS", "number_format": N},
            {"source": "prestamos", "header": "PRESTAMOS", "number_format": N},
            {"source": "venta_bruta", "header": "VENTA BRUTA", "number_format": M},
            {"source": "venta_neta", "header": "VENTA NETA DE RENOVACIONES", "number_format": M},
            {"source": "part_neta", "header": "PARTICIPACIÓN NETA DE RENOVACIONES", "number_format": P},
            {"source": "plazo_promedio", "header": "PLAZO PROMEDIO", "number_format": "0.00"},
            {"source": "tasa_promedio", "header": "TASA PROMEDIO", "number_format": P},
        ]},
    ],
}

recipe = {
    "schema_version": "1.0", "recipe_id": "estadisticas_consumo", "version": 1,
    "display_name": "Estadísticas diarias de Consumo",
    "description": "Cruza Cichero con SAC y arma Ventas por CPJ, Foto Mediodía y Cierre del Día.",
    "sector": "demo_comercial",
    "functional_validation": {"status": "pending", "note": (
        "PENDIENTE_VALIDACIÓN_FUNCIONAL: reglas deducidas de una planilla ficticia (Estadisticas_Dummy.xlsx): "
        "cruce CUIT=CUIL, CPJ=SUCURSAL de SAC, venta neta = CAP.OTORGADO − IMP.RETENIDO, día = última FEC.ALTA, "
        "recursos = usuarios de alta distintos, proyectado y venta diaria con días hábiles de la planilla.")},
    "numeric": {"rounding": "half_up"},
    "limits": {"max_rows": 50000},
    "inputs": inputs, "steps": steps, "outputs": outputs,
    "summary": {"processed_input": "cichero", "match_steps": ["cruce"]},
}

if __name__ == "__main__":
    OUT.write_text(json.dumps(recipe, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(OUT, len(steps), "steps")
