# ADR-0012 — Límites de archivos y lectura/escritura segura de XLSX

- Estado: Aceptada (2026-11-30). Valores numéricos provisionales, ajustables tras mediciones (hito 4) y revisión de Seguridad.

## Decisión
Chequeos en `app.core.excel.checks`, **antes** de abrir con openpyxl, en este orden (primer bloqueante corta):

| Control | Límite default | Issue |
|---|---|---|
| Bytes del archivo (también cortado en streaming por la API → 413) | 20 MB | `FILE_TOO_LARGE (bytes)` |
| Extensión `.xlsx` (case-insensitive) | — | `FILE_NOT_XLSX (extension)` |
| Firma ZIP válida; archivo OLE/CFB (cifrado o `.xls`) | — | `FILE_NOT_XLSX (not_zip / encrypted)` |
| Cantidad de entradas ZIP | 10 000 | `FILE_TOO_LARGE (zip_entries)` |
| Suma de tamaños descomprimidos declarados | 200 MB | `FILE_TOO_LARGE (uncompressed)` |
| Tamaño descomprimido por entrada (p. ej. `sharedStrings.xml`) | 50 MB (`Limits.max_entry_uncompressed_bytes`) | `FILE_TOO_LARGE (zip_entry)` |
| Ratio de compresión por entrada (≥ 256 KB) | 100:1 | `FILE_TOO_LARGE (compression_ratio)` |
| `xl/vbaProject.bin` presente o content-type `macroEnabled` | — | `FILE_HAS_MACROS` |
| `[Content_Types].xml` declara `spreadsheetml.sheet.main+xml` | — | `FILE_NOT_XLSX (not_spreadsheet)` |
| Cantidad de hojas | 20 | `TOO_MANY_SHEETS` |
| Filas de datos por entrada | 200 000 (o menor por receta) | `TOO_MANY_ROWS` |
| Columnas en la fila de encabezado | 200 | `TOO_MANY_ROWS (kind=columns)` |

Lectura:
- openpyxl con `read_only=True`, `data_only=True`, `keep_links=False`; `defusedxml` instalado (openpyxl lo usa automáticamente contra XML entity attacks). Justificación de la dependencia: mitigación estándar, pura Python, sin dependencias transitivas.
- Lectura por filas en streaming y corte apenas se supera el límite de filas.
- Nunca se ejecutan macros ni se evalúan fórmulas; vínculos externos ignorados.
- Excepciones de openpyxl/zipfile → `FILE_CORRUPT`, sin exponer el mensaje interno.

Escritura (`app.core.excel.writer`):
- Strings siempre como texto: valores que empiezan con `=`, `+`, `-`, `@`, tab o CR se escriben con `data_type='s'` explícito (prevención de *formula injection*), nunca como fórmula.
- Sin macros, sin vínculos externos, sin hojas ocultas. Nombres de hoja de la receta (validados).

Proceso:
- Worker con timeout (`PIANOFLOW_JOB_TIMEOUT_S`) y límites de memoria/CPU a nivel contenedor (compose: `mem_limit`), a definir por devops.

## Riesgos
- Los tamaños descomprimidos declarados en el ZIP pueden mentir: por eso `check_container` descomprime cada entrada por chunks de 1 MB contando bytes reales y corta al superar el límite por entrada o el total (costo: una pasada extra de descompresión, antes de abrir con openpyxl).
- `InputFileReport.detected_columns` solo lista títulos que coinciden con la receta (más `unrecognized_columns` como conteo); nunca texto libre de celdas. `SHEET_NOT_FOUND.available` lista solo hojas visibles.
- 200 000 filas en openpyxl puede tardar decenas de segundos: medir; ajustar límites antes de usar con volúmenes reales.

## Rollback
Límites por variables de entorno (`PIANOFLOW_MAX_UPLOAD_MB`, `PIANOFLOW_MAX_ROWS`) y `Limits`; sin cambios de contrato.
