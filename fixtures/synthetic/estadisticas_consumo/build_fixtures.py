"""Arma los archivos de entrada y los esperados desde Estadisticas_Dummy.xlsx (datos ficticios).

Uso: python build_fixtures.py RUTA/Estadisticas_Dummy.xlsx
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime
from pathlib import Path

import openpyxl

HERE = Path(__file__).resolve().parent


def rows(ws):
    return [list(r) for r in ws.iter_rows(values_only=True)]


def save(name, sheet, data):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet
    for r in data:
        ws.append(r)
    wb.save(HERE / name)


def js(v):
    return v.date().isoformat() if isinstance(v, datetime) else v.isoformat() if isinstance(v, date) else v


def main(src: str) -> None:
    wb = openpyxl.load_workbook(src, data_only=True)
    save("cichero.xlsx", "CICHERO", rows(wb["CICHERO"]))
    save("sac.xlsx", "SAC", rows(wb["SAC"]))
    cpj = {r[0]: r for r in rows(wb["Ventas por CPJ"])[1:]}
    foto = {r[0]: r for r in rows(wb["Foto Mediodía"])[1:]}
    # Días hábiles: los que reproducen la planilla de ejemplo (venta diaria = bruta/20; faltante/1).
    head = ["Sucursal", "Presupuesto", "Días hábiles del mes", "Días hábiles transcurridos", "Días hábiles restantes",
            "Logeo Recursos LUA", "Atenciones Exitosas", "Atenciones en Espera", "Tiempo en Espera"]
    save("planilla_sucursales.xlsx", "Sucursales",
         [head] + [[s, cpj[s][1], 20, 20, 1, *foto[s][3:7]] for s in cpj])
    expected = {name: [[js(v) for v in r] for r in rows(wb[name])]
                for name in ("Ventas por CPJ", "Foto Mediodía", "Cierre del Día")}
    (HERE / "expected.json").write_text(json.dumps(expected, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
