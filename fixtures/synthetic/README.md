# Fixtures sintéticos de PianoFlow

Todo es **ficticio** (`PENDIENTE_VALIDACIÓN_FUNCIONAL`): sucursales «Sucursal Demo A/B/C», ids `OP-000123`, sin personas, DNI ni CUIL.
Regenerar (determinista, bytes idénticos entre corridas): `uv run --with openpyxl python fixtures/synthetic/generate.py` desde la raíz.
Volumen para medir rendimiento (fuera del repo): `... generate.py --perf-rows 200000 --perf-dir /ruta/fuera/del/repo` (RNG sembrado).

## Cómo se calculó lo esperado (independiente del motor)
`generate.py` contiene los resultados escritos **a mano** (literales `CANON`, `EXPECTED_RESUMEN`, `EXPECTED_REF_RESUMEN`) con la aritmética
en comentarios, y un `_selfcheck_prestamos()` con `decimal.Decimal` puro que verifica sumas, promedios y totales. Además se verificó con un
script aparte que relee los `.xlsx` y recalcula el resumen sin usar el motor. `expected_report.json` (decimales como string, comparación exacta,
tolerancia 0 por ADR-0009) y `cases.json` (por caso: estado, issues, métricas) se emiten desde esos literales. Los tests de
`backend/tests/acceptance/` solo los leen.
Dato clave: en `A/WEB` el promedio `3500.77 / 2 = 1750.385` da `1750.39` con `half_up` y `1750.38` con `half_even` (receta usa `half_up`).

## demo_prestamos (`recipes/examples/demo_prestamos*.json`; cruce por `operacion_id`, ventas N:1 turnos)
| Archivo | Cubre | Resultado esperado |
|---|---|---|
| `ventas_ok` + `turnos_ok` | 12 ventas / 11 turnos; importes texto local (`1.000,50`) y nativos; fechas nativas, `d/m/Y` e ISO; ids con espacios/minúsculas; sin turno: OP-000011/12; turno sin venta: OP-000099 | `succeeded_with_warnings`; procesadas 12, emparejadas 10, sin coincidencia 2; `UNMATCHED_ROWS` warning (izq., 2) + info (der., 1); total 17202,22; período 28/11–30/11/2026; 11 filas de resumen |
| `ventas_variantes_ok` | encabezados con otra capitalización/espacios, columna extra, 2 filas en blanco, hoja «Portada» previa | mismo reporte que ok; `empty_rows_skipped=2` |
| `ventas_falta_columna` / `ventas_columna_renombrada` | falta `importe` / se llama `monto` (sin coincidencia aproximada) | `MISSING_COLUMNS` blocking; `failed`, sin reporte |
| `ventas_hoja_incorrecta` | hoja «Hoja1» | `SHEET_NOT_FOUND` blocking |
| `ventas_vacio` | solo encabezados | `EMPTY_FILE` blocking |
| `ventas_encabezado_desplazado` | títulos en filas 1–2, encabezado en fila 3 (receta: fila 1) | `HEADER_NOT_FOUND` blocking |
| `ventas_valores_invalidos` | `12abc`, `10,255` (3 decimales), fecha `2026-13-45` | 3 `INVALID_VALUES` blocking (`type`, `scale_exceeded`, `type` en `fecha`) |
| `ventas_clave_nula` | `operacion_id` vacío | `INVALID_VALUES`/`null_not_allowed` blocking (o `EMPTY_KEY_VALUES`, ver discrepancias) |
| `turnos_duplicados` | OP-000003 dos veces en turnos | `DUPLICATE_KEYS` warning; OP-000003 sin canal (`UNMATCHED_ROWS` `reason=duplicate_key` 1) + 2 sin turno; emparejadas 9; total sigue 17202,22 |
| `ventas_ceros_iniciales` + `turnos_ceros_iniciales` | `"000101"` texto empareja; celda numérica `103` ≠ `"000103"` (la receta no usa `strip_leading_zeros`) | emparejadas 2, sin coincidencia 1; total 600,00 |
| `archivo_no_xlsx.xlsx` | texto con extensión xlsx | `FILE_NOT_XLSX` blocking |
| `ventas_corrupto.xlsx` | ZIP truncado | `FILE_NOT_XLSX`/`FILE_CORRUPT` blocking |
| `ventas_macro.xlsm`, `ventas_macro_disfrazado.xlsx` | libro + `xl/vbaProject.bin` simulado (bytes ficticios) | `FILE_NOT_XLSX` (`macro_enabled`) / `FILE_HAS_MACROS` blocking |

## demo_consolidado (apilado de 3 ventas + turnos + catálogo de sucursales; ADR-0015)
| Archivo | Cubre | Resultado esperado |
|---|---|---|
| `ventas_parte1..3` + `turnos` + `sucursales` | 15 ventas apiladas en orden de carga (`archivo_origen` 1/2/3); «  sucursal demo b » (normalización); «Sucursal Demo Z» fuera del catálogo | 15 filas en el detalle; join turnos: 12 emparejadas, 3 sin turno, 1 turno sin venta; join sucursales: 13 con región, 2 sin región; total 8288.45 |
| mismo, orden [3,1,2] | `archivo_origen` sigue el orden de carga | mismo resumen, otro `archivo_origen` |
| solo `ventas_parte1` | un archivo | 5 filas; turnos 4/1/9 |
| `sucursales_duplicada` | B con dos regiones | `DUPLICATE_KEYS` warning; 4 filas de B sin región; 15 filas en el detalle |
| `ventas_otra_estructura` (2.º archivo) | falta `importe` | `MISSING_COLUMNS` blocking (`file_index` 2); sin reporte |
| `ventas_parte1` x11 | límite de archivos | `TOO_MANY_FILES` blocking |

`expected_consolidado.json` y `cases.json` se escriben a mano en `generate.py` (aritmética en comentarios + selfcheck Decimal sin motor).
/
## demo_referidos (hoja «Referidos» con encabezado en fila 2; altas por índice de hoja)
| Archivo | Cubre | Resultado esperado |
|---|---|---|
| `referidos_ok` + `altas_ok` | documentos con ceros/puntos, alta ISO, celda numérica | procesados 7, emparejados 5, sin alta 2, alta sin referido 1 (info); resumen A 3/3, B 2/1, C 2/1 |
| `referidos_duplicados` | R-0008 repite doc de R-0001 (`0012345`) | `DUPLICATE_KEYS` warning; excluidas 1; procesadas 8; mismo resumen que ok |
| `altas_duplicadas` | doc 12345 repetido en altas (1:1) | `DUPLICATE_KEYS` warning; R-0001 sin alta (`duplicate_key`); emparejados 4; A 3/2 |
| `referidos_encabezado_en_fila1` | encabezado en fila 1 (receta: fila 2) | `HEADER_NOT_FOUND` blocking |

## demo_claves (ADR-0016: claves por par de columnas, `compare` y step `normalize`)
Recetas de prueba en `demo_claves/recipe_*.json` (NO están en `recipes/examples`, no integran el catálogo). `stock.xlsx` (9 filas, CUIL ficticio prefijo 99 con guiones/puntos/espacios/vacío/«S/D») y `bajas.xlsx` (8 filas, documento sin guiones; una duplicada, una con espacios, una con ceros, una sin stock). Esperados a mano en `generate.py` + `expected_claves.json`.
| Receta | Cubre | Resultado esperado |
|---|---|---|
| A `recipe_a` | par `cuil`↔`nro_documento` con `compare remove_chars "-. "` | emparejadas 4, sin coincidencia 5 (incluye 1 clave vacía), duplicadas 2 filas (1 clave), CUIL original intacto |
| B `recipe_b` | `normalize` (digits_only into `cuil_limpio`) → join → `normalize` (upper+strip_accents, capitalize) | emparejadas 3 (la baja con espacios no empareja sin compare), claves vacías 2, `emptied_by_normalize` 1 |
| C `recipe_c` | clave compuesta `["producto", par con compare]` | emparejadas 3, sin coincidencia 6, claves vacías 1 |
| `recipe_error_tipos` | par `importe`(decimal)↔`nro_documento`(texto) | `RecipeDefinitionError` `type_mismatch`, mensaje con títulos visibles |
Total de importes 2046,50 y 9 filas en todas las salidas. Convención del motor: `unmatched_left` = `left_rows − matched` (incluye claves vacías).
