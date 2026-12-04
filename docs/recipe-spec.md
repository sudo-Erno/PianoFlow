# Especificación de recetas — `schema_version` 1.0

> Fuente de verdad de implementación: los modelos pydantic de `backend/app/core/recipes/schema.py`. De ellos se genera `recipes/schema/recipe-1.0.schema.json` (JSON Schema 2020-12) y un test verifica que el archivo generado esté actualizado. Este documento describe el contrato; si difiere del código, **el cambio debe reflejarse aquí** y comunicarse a backend-api y frontend.
>
> Todas las columnas, claves y reglas de los ejemplos son **ficticias** — `PENDIENTE_VALIDACIÓN_FUNCIONAL`. No representan exportaciones reales de Cichero, George ni reglas de Banco Piano.

## 1. Conceptos

- **Entrada (`input`)**: un archivo `.xlsx` que el operador carga. Define hoja, fila de encabezado y columnas esperadas con tipo (esquema de fuente → esquema canónico).
- **Dataset**: tabla nombrada. Cada entrada produce un dataset con su `id`; cada step produce un dataset con su `id`. Los datasets son inmutables: un step nunca modifica su entrada.
- **Step**: operación de la allowlist con parámetros declarativos. No existen expresiones libres, `eval`, SQL ni código.
- **Salida (`outputs`)**: hojas del `report.xlsx` con columnas, encabezados y orden. `issues.xlsx` y `manifest.json` se generan siempre con formato fijo.

## 2. Estructura de primer nivel

`additionalProperties: false` en todos los objetos (campos desconocidos → error).

| Campo | Tipo | Req. | Descripción |
|---|---|---|---|
| `schema_version` | `"1.0"` (const) | sí | Versión del contrato de receta |
| `recipe_id` | string `^[a-z][a-z0-9_]{2,63}$` | sí | Identificador estable de la receta (no de la versión) |
| `version` | integer ≥ 1 | sí | Versión de la receta; junto con `recipe_id` identifica una `recipe_version` |
| `display_name` | string 3–80 | sí | Nombre cotidiano visible al operador |
| `description` | string ≤ 200 | sí | Una frase para la tarjeta |
| `sector` | string `^[a-z][a-z0-9_]{1,63}$` | sí | Código del sector dueño; debe existir en la tabla `sectors` al hacer seed |
| `functional_validation` | objeto `{status: "pending"\|"approved", note: string}` | sí | `pending` = `PENDIENTE_VALIDACIÓN_FUNCIONAL`. La UI muestra un aviso «Proceso de demostración / pendiente de validación» si es `pending` |
| `numeric` | objeto `{rounding: "half_up"\|"half_even"}` | sí | Política de redondeo de la receta, **sin default** (ver §7) |
| `limits` | objeto `{max_rows?: int}` | no | Solo puede **reducir** `Limits.max_rows_per_input` |
| `inputs` | array 1–10 de `InputSpec` | sí | §3 |
| `steps` | array 1–50 de `Step` | sí | §5, se ejecutan en orden |
| `outputs` | `OutputSpec` | sí | §6 |
| `summary` | `{processed_input: input_id, match_steps?: [step_id...], match_step?: step_id}` | sí | De dónde salen las métricas. `match_steps` (1–10 joins, ordenados; ADR-0015) lista los cruces informados en `metrics.joins`; `match_step` (legado) equivale a `[match_step]`; no se admiten ambos. Las métricas de primer nivel (`processed/matched/unmatched`) salen del **primer** join de la lista |

## 3. `InputSpec`

| Campo | Tipo | Req. | Descripción |
|---|---|---|---|
| `id` | string `^[a-z][a-z0-9_]{1,31}$` | sí | Nombre del dataset y clave en la API (`uploads.input_id`) |
| `label` | string ≤ 60 | sí | «Ventas (archivo de ejemplo)» |
| `help` | string ≤ 300 | sí | Ayuda «¿Qué archivo tengo que subir?» |
| `example_filename` | string | no | Ejemplo de nombre de archivo esperado |
| `required` | bool | sí | Si falta → `INPUT_MISSING` (blocking) |
| `formats` | `["xlsx"]` (const en v1.0) | sí | `.xlsm`, `.xls`, `.csv` no admitidos |
| `sheet` | string (nombre exacto) \| integer ≥ 0 (índice) | sí | Siempre explícito. Nombre: comparación exacta tras `trim`. Índice: 0 = primera hoja **visible** |
| `header_row` | integer ≥ 1 | sí | Fila Excel (1-based) donde están los títulos. Nunca se asume la fila 1 |
| `period_column` | nombre de columna `date` | no | Si está, el reporte de validación informa el período (mín–máx) |
| `columns` | array 1–200 de `ColumnSpec` | sí | Columnas esperadas |
| `multiple` | `{max_files: 1..50, source_column?: col}` | no | ADR-0015 §1.3. La entrada acepta de 1 a `max_files` archivos con la **misma estructura** (hoja, `header_row`, columnas). Cada uno se valida por separado y se apilan en el orden de carga. `source_column` agrega una columna `string` con el nº de archivo (`"1"`, `"2"`, …; nunca el nombre) y no puede coincidir con una columna de la entrada. Más archivos que `max_files`, o más de uno en una entrada sin `multiple` → `TOO_MANY_FILES` (blocking). Un archivo inválido bloquea toda la entrada; los issues llevan `file_index` (base 1). `row_count` del reporte es el total |

### 3.1 `ColumnSpec`

| Campo | Tipo | Req. | Descripción |
|---|---|---|---|
| `name` | string `^[a-z][a-z0-9_]{0,62}$` | sí | Nombre canónico del dataset |
| `header` | string | no | Título tal como viene en el Excel; default = `name`. Match: `trim` + colapso de espacios + `casefold`, **sin coincidencia aproximada** |
| `type` | `"string"\|"integer"\|"decimal"\|"date"` | sí | §3.2 |
| `required` | bool | sí | La columna debe existir. Faltante → `MISSING_COLUMNS` blocking. Opcional faltante → se crea vacía + `MISSING_COLUMNS` info |
| `allow_null` | bool | no (default `true`) | Si `false`, celdas vacías → `INVALID_VALUES` (`reason=null_not_allowed`) |
| `on_invalid` | `"blocking"\|"warning"` | no (default `"blocking"`) | Severidad de valores no convertibles. Con `warning` la celda queda nula y la fila se reporta |
| `normalize` | array de `Normalizer` | no | Solo `type: "string"`. Se aplican en orden al leer |
| `scale` | integer 0–10 | si `decimal` | Decimales de la columna |
| `decimal_separator` | `","\|"."` | si `decimal` | Para celdas de texto. Celdas numéricas nativas no lo usan |
| `thousands_separator` | `"."\|","\|""` | no (default `""`) | Debe diferir de `decimal_separator` |
| `date_formats` | array de formatos de la allowlist | si `date` | Para celdas de texto. Allowlist: `%d/%m/%Y`, `%Y-%m-%d`, `%d-%m-%Y`, `%d.%m.%Y`, `%Y%m%d`. Formatos mes-primero no admitidos en v1 |

Columnas extra del archivo se ignoran (no se leen ni copian). Filas completamente vacías se omiten y se cuentan en `empty_rows_skipped`.

### 3.2 Tipos y conversión

| Tipo | Celda numérica nativa | Celda texto | Celda fecha nativa | Notas |
|---|---|---|---|---|
| `string` | Entero exacto → sin `.0` (`123`); no entero → representación decimal más corta | tal cual | `YYYY-MM-DD` | **Identificadores siempre `string`**. Si el Excel ya perdió ceros iniciales, no se pueden recuperar: usar `strip_leading_zeros` en ambos lados del cruce |
| `integer` | Debe ser entero exacto | Dígitos con signo opcional | inválido | Fuera de int64 → inválido |
| `decimal` | `Decimal(repr(float))`; si tiene más decimales que `scale` → inválido (`reason=scale_exceeded`), **no se redondea en silencio** | Según separadores; sin símbolos de moneda | inválido | Nunca `float64` en el dataset (§7) |
| `date` | inválido | Según `date_formats`, en orden; si dos formatos dan fechas distintas → inválido (`reason=ambiguous_date`) | Se toma la fecha; la hora se descarta | Fechas sin zona; se interpretan como fecha calendario de `America/Argentina/Buenos_Aires` |

Fórmulas: se lee el **valor cacheado** (`data_only=True`); una fórmula sin valor cacheado se trata como celda vacía y se informa `INVALID_VALUES` (`reason=formula_without_value`). Nunca se evalúan fórmulas.

### 3.3 `Normalizer` (allowlist, ADR-0016)

Un `Normalizer` es un **string** (limpiezas sin parámetros) o un **objeto** `{"fn": ..., ...}`. `"trim"` y `{"fn": "trim"}` son equivalentes. Se aplican **en el orden de la lista**; un valor nulo sigue nulo. Son literales y deterministas: no hay regex del usuario, `eval` ni expresiones. Se admiten en `ColumnSpec.normalize` (al leer), en el step `normalize` y en `join.on[].compare`.

| fn | Parámetros | Efecto | Nombre en el asistente |
|---|---|---|---|
| `trim` | — | Quita espacios (blancos) al inicio y al final | Quitar espacios al inicio y al final |
| `collapse_whitespace` | — | Reemplaza cada tramo de blancos por un espacio (no recorta bordes) | Unificar espacios |
| `remove_spaces` | — | Quita todos los blancos | Quitar todos los espacios |
| `upper` / `lower` | — | Mayúsculas / minúsculas (reglas Unicode de Python) | Todo en MAYÚSCULAS / minúsculas |
| `capitalize` | — | Cada palabra (tramo sin blancos): primera letra en mayúscula, el resto en minúscula; los blancos se conservan | Primera Letra En Mayúscula |
| `strip_accents` | — | Quita marcas diacríticas (NFD), **conserva ñ/Ñ**, devuelve NFC | Quitar acentos |
| `strip_leading_zeros` | — | Quita ceros a la izquierda (`"000"` queda `"0"`; `""` queda `""`) | Quitar ceros a la izquierda |
| `digits_only` | — | Deja solo 0–9 | Dejar solo números |
| `alnum_only` | — | Deja solo letras y números Unicode (categorías L* y N*); conserva ñ y acentos | Dejar solo letras y números |
| `remove_chars` | `chars`: 1–20 caracteres imprimibles | Quita cada uno de esos caracteres (literal) | Quitar caracteres |
| `replace` | `find`: 1–50, `with`: 0–50 (ambos obligatorios, sin caracteres de control) | Reemplazo literal, de izquierda a derecha, sin solapar | Reemplazar texto |
| `pad_left` | `length`: 1–50, `char`: 1 carácter imprimible (default `"0"`) | Completa a la izquierda hasta `length`; si ya es más largo, no se toca (`""` también se completa) | Completar a la izquierda |
| `keep_left` / `keep_right` | `length`: 1–200 | Conserva los primeros / últimos N caracteres (code points) | Quedarse con los primeros / últimos N caracteres |
| `empty_as_null` | — | `""` pasa a nulo (un texto de blancos no) | Tratar texto vacío como dato faltante |

Un `fn` o parámetro desconocido, faltante o fuera de rango es error de receta `invalid_value` con `message_es` que nombra la limpieza con el nombre del asistente (p. ej. «La limpieza «Quitar caracteres» necesita indicar «Caracteres a quitar».»). Los casos de referencia están en `fixtures/synthetic/normalizer_cases.json` (lista de `{normalizers, input, expected}`; `expected: null` = valor nulo); el motor y la vista previa del frontend deben coincidir con ellos. Serialización canónica (hash de receta): sin parámetros se emite el string; con parámetros, el objeto.

**Resultado vacío (regla fija):** las funciones puras pueden devolver `""` (ver los casos), pero al terminar la cadena de `ColumnSpec.normalize` (si tiene limpiezas) y del step `normalize`, un `""` se convierte **siempre** en nulo, que en las salidas se muestra como `null_label`. En `join.on[].compare` un valor vacío o nulo cuenta como clave vacía. Los textos vacíos sin limpiezas no se tocan.

Cambio de comportamiento (ADR-0016): `strip_accents` conserva la ñ (antes la convertía en n).

## 4. Nombres y referencias

- `inputs[].id` y `steps[].id` comparten un único espacio de nombres (únicos entre sí).
- Un step solo puede referenciar datasets definidos **antes** (inputs o steps previos): una referencia hacia adelante, circular o a sí mismo es error de receta `forward_reference` con el path del campo (p. ej. `steps.0.left`). Los cruces pueden encadenarse (`A ⋈ B → rel1`, `rel1 ⋈ C → rel2`).
- `load_recipe` resuelve el esquema (columnas y tipos) de cada dataset y rechaza referencias a columnas inexistentes o tipos incompatibles.

## 5. Steps (allowlist de operaciones)

Campos comunes: `id` (string, mismo patrón que `inputs[].id`), `op`, `label?` (string 1–60, nombre legible para el administrador y la pantalla de resultados; si falta se usa el `id`), `description?` (string ≤ 200, aparece en `issues.xlsx`).

### 5.1 `select`
`{input, columns: [col...]}` — conserva solo esas columnas en ese orden.

### 5.2 `rename`
`{input, mapping: {viejo: nuevo}}` — sin colisiones con columnas existentes.

### 5.3 `normalize` («Limpiar valores»)
`{input, columns: {col: [Normalizer...]}, into?: {col: columna_nueva}}`

- `input`: cualquier dataset anterior (fuente o resultado de un step), antes o después de cruzar. Solo columnas `string`.
- `into` (opcional): escribe el resultado de `col` en una columna **nueva** al final del dataset y conserva la original. `col` debe estar en `columns`; la columna nueva no puede existir ni repetirse (`column_collision`).
- No elimina filas. Si la limpieza deja vacío (nulo o `""`) un valor que antes tenía contenido, emite `INVALID_VALUES` severidad `info` con `params.reason = "emptied_by_normalize"`, `column` = columna destino y `count`.
- Admite `label`.

### 5.4 `filter`
`{input, match: "all"|"any", conditions: [{column, op, value?|values?}], reason: string}`

- `op`: `eq`, `ne`, `gt`, `gte`, `lt`, `lte` (con `value`), `in` (con `values`, 1–500 elementos), `not_null`, `is_null` (sin valor).
- Valores literales tipados según la columna: `decimal` como string (`"100.00"`), `date` como `"YYYY-MM-DD"`, `integer` como número, `string` como string.
- Comparaciones con nulo (`eq`, `gt`, …) son falsas: la fila se excluye. Documentar en la receta si eso se quiere.
- Las filas excluidas **siempre** generan `ROWS_EXCLUDED` (info) con `params.reason` = `reason` y quedan en el detalle de `issues.xlsx`.

- `value_column` (ADR-0018): compara contra otra columna de la misma fila en lugar de un literal.
  - Solo con `eq`, `ne`, `gt`, `gte`, `lt` y `lte`.
  - Las dos columnas tienen que ser del mismo tipo.
  - Si alguna es nula, la fila no cumple la condición.

### 5.5 `join`
```json
{"id": "relacion", "op": "join", "left": "ventas", "right": "turnos",
 "on": ["operacion_id"], "how": "left", "cardinality": "N:1",
 "on_unmatched": "report", "on_duplicate_key": "report",
 "right_columns": ["canal"]}
```

Claves con nombres distintos y limpieza solo para comparar (ADR-0016 §1):
```json
"on": ["sucursal", {"left": "operacion_id", "right": "nro_operacion", "compare": [{"fn": "remove_chars", "chars": "-"}]}]
```

| Campo | Valores | Semántica |
|---|---|---|
| `on` | 1–5 elementos: `"col"` (mismo nombre en ambos lados) o `{left, right, compare?, apply_to_result?}` | Clave simple o compuesta; se pueden mezclar ambas formas. `left` existe en la izquierda y `right` en la derecha con **el mismo tipo** (si no, `type_mismatch`). `compare` (lista de `Normalizer`, solo columnas `string`) se aplica a ambos lados para comparar. Sin `apply_to_result`, los valores originales quedan intactos en el resultado. Si el valor comparado queda vacío cuenta como clave vacía (`EMPTY_KEY_VALUES`) |
| `how` | `inner` \| `left` | `left` conserva todas las filas de la izquierda; `inner` conserva solo las emparejadas. No hay `right`/`outer`/`cross` |
| `cardinality` | `1:1` \| `1:N` \| `N:1` | Lado que debe tener clave única: `1:1` ambos, `1:N` izquierda, `N:1` derecha. `N:N` no existe |
| `on_unmatched` | `report` \| `error` | Filas izquierdas sin pareja → `UNMATCHED_ROWS` con severidad `warning` (`report`) o `blocking` (`error`). En `inner` las filas se quitan del resultado pero **igual se reportan** |
| `on_duplicate_key` | `report` \| `error` | Claves repetidas en un lado que debe ser único. `error` → `CARDINALITY_VIOLATION` blocking. `report` → esas filas del lado único **se excluyen del emparejamiento** (nunca se multiplican filas), se reportan como `DUPLICATE_KEYS` warning, y las filas del otro lado que solo podían emparejar con ellas cuentan como no emparejadas con `params.reason = "duplicate_key"` |
| `right_columns` | columnas de la derecha a incorporar; default: todas menos las claves derechas | Si un nombre existe en ambos lados → error de receta (no hay sufijos automáticos). Una clave derecha con nombre distinto del izquierdo se puede pedir explícitamente |

Reglas fijas:
- `on[].apply_to_result` (booleano, default `false`, requiere `compare`) conserva las limpiezas de esa clave también en el resultado del cruce: transforma la clave izquierda y la derecha si fue pedida en `right_columns`. Se aplica una sola vez a los valores originales de cada columna, incluidas filas sin pareja; un resultado vacío pasa a nulo y emite `INVALID_VALUES` informativo (`reason=emptied_by_normalize`). No altera las fuentes ni otras columnas. Los pasos posteriores reciben los valores limpios. El serializador omite el campo cuando es falso, conservando los contratos y hashes de las recetas anteriores.
- Duplicados, faltantes y cardinalidad se evalúan sobre la **clave comparada** (después de `compare`). Métricas e issues no cambian; `params.keys` y `column` usan los nombres izquierdos. Rutas de error: `type_mismatch` entre lados → `steps.N.on.I.right`; columna inexistente → `.left` o `.right` según el lado (en la forma string, `steps.N.on.I`); `compare` sobre columna no string → `steps.N.on.I.compare`.
- Claves con algún componente nulo (o texto vacío) nunca emparejan; se reportan en `EMPTY_KEY_VALUES` (ADR-0013) con `params.side` y `params.keys`: severidad de `on_unmatched` (o blocking si es `error`) en la izquierda, `info` en la derecha. No se duplican en `UNMATCHED_ROWS`. En la lectura, una columna usada como clave en `join`/`deduplicate` con `allow_null: false` y celda vacía también emite `EMPTY_KEY_VALUES` (no `INVALID_VALUES`).
- Filas de la derecha sin pareja → `UNMATCHED_ROWS` severidad `info`, `params.side = "right"`.
- Invariante verificado por el motor: en `left`, `output_rows == left_rows`; en `inner`, `output_rows == matched_left_rows`. Si no se cumple → `CARDINALITY_VIOLATION` blocking (protección ante bugs).

### 5.5.1 `union` (apilar datasets)
`{inputs: [dataset, dataset, ...] (2–10, sin repetir), source_column?: col}`

- Todos los datasets tienen el mismo conjunto de columnas con el mismo tipo y escala (por nombre, sin importar el orden). Si no, error de receta `union_schema_mismatch` con el detalle; nunca se completan columnas con nulos.
- `source_column` agrega una columna `string` con el id del dataset de origen; si el nombre ya existe → `column_collision`.
- Orden: el de `inputs` y, dentro de cada uno, el original. No deduplica (usar `deduplicate`). Conserva la trazabilidad de fila de origen para `issues.xlsx`.

### 5.6 `aggregate` (incluye group by)
`{input, group_by: [col...], measures: [{fn, field?, as, scale?}]}`

- `fn`: `sum` (integer/decimal), `count` (sin `field`: filas; con `field`: no nulos), `min`, `max` (integer/decimal/date), `mean` (integer/decimal; **requiere `scale`**, se redondea con `numeric.rounding`).
- `group_by` puede ser vacío (total general). Los nulos en columnas de agrupación forman su propio grupo (se muestran con `outputs.null_label`).
- `sum` de decimales conserva la escala de la columna. `sum` ignora nulos y, si hubo nulos, emite `INVALID_VALUES` info con `params.reason = "nulls_ignored_in_sum"`.
- Orden de salida: por `group_by` ascendente, nulos al final (determinista).

### 5.7 `deduplicate`
`{input, keys: [col...], keep: "first"|"none", report: "warning"|"info"}`

- `first`: conserva la primera aparición según el orden original del archivo (fila Excel); `none`: elimina todas las apariciones de claves repetidas.
- Siempre emite `DUPLICATE_KEYS` con la severidad de `report` y el detalle de filas eliminadas en `issues.xlsx`. No existe deduplicación silenciosa.

### 5.8 `calculate`
`{input, column, type: "decimal"|"integer", scale?, expr}` — agrega (o reemplaza si se declara `replace: true`) una columna.

- `expr` es un árbol JSON, profundidad máx. 5: `{"op": "add"|"sub"|"mul"|"div", "args": [operando, operando]}` o `{"op": "round", "decimals": n, "mode"?: "half_up"|"half_even", "args": [operando]}`.
- Operando: `{"column": "nombre"}` (integer/decimal), `{"value": "1.21"}` (literal decimal como string), u otra `expr`.
- Aritmética decimal exacta; el resultado se cuantiza a `scale` con `numeric.rounding` (o `round.mode`). `type: integer` exige que el resultado sea entero exacto o pase por `round` con `decimals: 0`.
- Nulo en cualquier operando → resultado nulo. División por cero → nulo + `INVALID_VALUES` warning (`reason=division_by_zero`).

### 5.8.1 `constant` («Agregar columna fija», ADR-0018)
`{"op": "constant", "input", "column", "type": "string|integer|decimal|date", "scale"?, "value"}`.
- Agrega una columna nueva con el mismo valor en todas las filas.
- Sirve para rotular una fila de total o para cruzar contra un resultado de una sola fila.
- `scale` es obligatorio solo para `decimal`.
- `value` sigue las reglas de los literales de `filter`.
- Si la columna ya existe, es error de receta (`column_collision`).

### 5.8.2 `fill_null` («Completar vacíos», ADR-0018)
`{"op": "fill_null", "input", "values": {"col": valor}}`, con 1 a 50 columnas.
- Reemplaza los nulos por el valor indicado, que tiene que ser compatible con el tipo de la columna.
- Es una política explícita de la receta, así que no emite observaciones.
- No elimina filas.

### 5.9 `validate`
`{input, severity: "warning"|"blocking", rules: [Rule...]}` — no transforma: su dataset de salida es igual a la entrada.

| Rule | Parámetros | Issue |
|---|---|---|
| `not_null` | `columns` | `INVALID_VALUES` (`reason=null_not_allowed`) |
| `unique` | `columns` | `DUPLICATE_KEYS` |
| `row_count_equals` | `other_dataset` | `CONTROL_MISMATCH` (`params.expected`, `params.actual` = recuentos) |
| `sum_equals` | `column`, `other_dataset`, `other_column`, `tolerance` (decimal string, default `"0"`) | `CONTROL_MISMATCH` (`params.difference` como string decimal; totales de control, no filas) |

## 6. `OutputSpec`

```json
{"file_basename": "estadisticas_prestamos_demo", "null_label": "Sin dato",
 "sheets": [{"dataset": "...", "sheet_name": "...", "columns": [{"source": "...", "header": "...", "number_format": "#,##0.00"}]}]}
```

- `file_basename`: `^[a-z0-9_]{3,60}$`. La API construye el nombre de descarga: `{file_basename}_{período}_{AAAAMMDD-HHMM}.xlsx` (ver api-contract.md §6).
- `sheets`: 1–10; `sheet_name` ≤ 31 caracteres, sin `[]:*?/\`; únicos. `sort_by?` (1–5 columnas del dataset, ascendente, nulos al final, orden estable) ordena las filas de la hoja de forma determinista.
- `columns`: orden exacto de salida; `source` debe existir en el dataset; `number_format` de allowlist: `0`, `#,##0`, `#,##0.00`, `0.00`, `0.00%` (ADR-0018), `dd/mm/yyyy`, `@`.
- `columns[].normalize?` (ADR-0019): lista ordenada de limpiezas para esa columna de texto, con la misma allowlist que las entradas. Se aplica al escribir el reporte, después del cruce, cálculos y ordenamiento, sin cambiar el dataset ni otras columnas u hojas. Por ejemplo: `{"source": "nombre", "header": "Nombre", "normalize": ["trim", "upper"]}`. No admite columnas numéricas o de fecha. Sin el campo, los valores no se transforman.
- En el posprocesamiento, los nulos conservan `null_label` y un texto que queda vacío también usa esa etiqueta. Si un texto no vacío se vacía por una limpieza, se informa `INVALID_VALUES` con severidad `warning`, `reason=emptied_by_normalize`, `phase=output`, hoja, columna y cantidad, sin valores de celdas.
- Los strings se escriben siempre como texto (`data_type = "s"`); valores que empiezan con `=`, `+`, `-`, `@` se escriben como texto literal, nunca como fórmula (ADR-0012).

### 6.1 `issues.xlsx` (formato fijo, generado por el motor)

Hojas `Resumen`, `Observaciones` (Severidad, Descripción, Archivo / paso, Columna, Cantidad, Primera fila, Código) y `Detalle` (Severidad, Fuente / paso, **Archivo**, Fila Excel, Columna, Motivo, Código). «Archivo» es el número de carga (base 1) y queda vacío en entradas simples; se propaga por joins y uniones. Se muestran los `label` de pasos y fuentes (no ids), el motivo siempre tiene texto legible y los conteos se pluralizan («1 registro», «3 registros»). El código técnico va en la última columna, para soporte.

| Hoja | Contenido |
|---|---|
| `Resumen` | Proceso, versión, fecha de ejecución, `execution_id`, estado, archivos (nombre de entrada, SHA-256, filas), métricas `headline`, aviso de validación funcional pendiente |
| `Observaciones` | Una fila por `Issue` agregado: código, severidad, descripción en español (catálogo en `app/core/messages.py`, ADR-0013), archivo/paso, columna, cantidad |
| `Detalle` | Una fila por caso: código, severidad, entrada/paso, fila Excel, columna y motivo. **No incluye valores de celdas** (decisión de implementación: el nº de fila basta para ubicar el caso). Tope `Limits.max_issue_detail_rows`; si se supera se indica en `Resumen` |

### 6.2 `manifest.json`

`{recipe_id, recipe_version, recipe_sha256, executed_at, execution_id, input_hashes, status, metrics, issues, artifacts:[{kind, sha256, size_bytes}]}`. Sin datos de filas.

## 7. Política numérica y de fechas

- Columnas `decimal` se representan como decimal de escala fija (`pl.Decimal(38, scale)` o enteros escalados; **prohibido `float64`**).
- `numeric.rounding` es obligatorio en cada receta: `half_up` (= `ROUND_HALF_UP` de Python, mitad se aleja de cero; equivale a `REDONDEAR` de Excel — recomendado para paridad con reportes manuales) o `half_even` (bancario). La elección por receta es `PENDIENTE_VALIDACIÓN_FUNCIONAL`.
- Redondeo solo ocurre en: `calculate` (cuantización final / `round`), `aggregate.mean`. Nunca al leer.
- Comparaciones de salida contra esperados: igualdad exacta de decimales salvo tolerancia documentada en el test.

## 8. Issues

```json
{"code": "UNMATCHED_ROWS", "severity": "warning", "input_id": null, "step_id": "relacion",
 "column": "operacion_id", "row_ref": 7, "count": 12, "params": {"side": "left"}}
```

- `row_ref`: fila Excel del primer caso (si aplica); `count`: casos agregados. Un `Issue` agrupa por `(code, severity, input_id, step_id, column, params.reason/side)`.
- `params` **nunca** contiene valores de celdas (PII); solo nombres de columnas, límites, recuentos, razones, totales de control.

| Código | Severidad típica | Origen | `params` |
|---|---|---|---|
| `FILE_NOT_XLSX` | blocking | checks | `reason`: `extension`\|`not_zip`\|`not_spreadsheet`\|`encrypted` |
| `FILE_CORRUPT` | blocking | checks, reader | — (ADR-0013; reemplaza `FILE_NOT_XLSX/corrupt`) |
| `FILE_HAS_MACROS` | blocking | checks | — (ADR-0013; incluye `.xlsm`, `vbaProject.bin` y content-types con macros) |
| `FILE_TOO_LARGE` | blocking | checks | `reason`: `bytes`\|`uncompressed`\|`compression_ratio`\|`zip_entries`; `limit` |
| `TOO_MANY_SHEETS` | blocking | checks | `limit`, `actual` |
| `SHEET_NOT_FOUND` | blocking | reader | `expected` (nombre o índice), `available` (nombres de hojas) |
| `HEADER_NOT_FOUND` | blocking | reader | `header_row` (fila vacía o sin ningún título esperado) |
| `MISSING_COLUMNS` | blocking / info | reader | `columns` (headers esperados faltantes) |
| `EMPTY_FILE` | blocking | reader | — |
| `INVALID_VALUES` | según `on_invalid` / step | reader, calculate, validate, aggregate | `reason`: `type`\|`scale_exceeded`\|`ambiguous_date`\|`null_not_allowed`\|`formula_without_value`\|`division_by_zero`\|`nulls_ignored_in_sum`; `expected_type` |
| `TOO_MANY_ROWS` | blocking | reader | `limit`; también si se supera `max_columns` con `kind=columns` |
| `INPUT_MISSING` | blocking | validate_inputs | — (usa `input_id`) |
| `TOO_MANY_FILES` | blocking | reader | `limit` (`max_files`, o 1 si la entrada no es `multiple`), `actual` |
| `EMPTY_KEY_VALUES` | warning / info / blocking | reader, join, deduplicate | `keys`, `side`? |
| `DUPLICATE_KEYS` | warning / info / blocking | join, deduplicate, validate | `keys`, `distinct_keys` (nº de claves distintas repetidas), `side`? ; `count` = **filas afectadas** (todas las de grupos repetidos) |
| `UNMATCHED_ROWS` | warning / blocking / info | join | `side`: `left`\|`right`; `reason`?: `duplicate_key` |
| `CARDINALITY_VIOLATION` | blocking | join | `expected`, `side` |
| `ROWS_EXCLUDED` | info | filter, deduplicate | `reason` (texto de la receta) |
| `CONTROL_MISMATCH` | según `validate.severity` | validate | `rule`, `expected`, `actual` / `difference` |
| `JOB_FAILED` | blocking | worker (no motor) | `reason`: `timeout`\|`internal_error`\|`input_hash_mismatch`\|`worker_lost`\|`queue_unavailable` |
| `EXECUTION_EXPIRED` | info | API/retención | — |

Códigos agregados por arquitectura respecto a la lista inicial: `TOO_MANY_SHEETS`, `INPUT_MISSING`, `ROWS_EXCLUDED`, `CONTROL_MISMATCH`. Se comunican a producto-ux para su copy.

## 9. Validación semántica en `load_recipe`

Errores de receta (`RecipeDefinitionError`), dirigidos al administrador:

1. Esquema JSON (tipos, enums, patrones, `additionalProperties`).
2. Ids únicos; referencias a datasets definidos antes (`forward_reference` si no); `summary.processed_input` es un input; `summary.match_steps`/`match_step` son `join`.
3. Columnas referenciadas existen en el dataset de entrada del step, con tipo compatible (p.ej. `sum` sobre `string` → error).
4. `join`: cada par `left`/`right` existe y es del mismo tipo; `compare` solo sobre `string`; sin claves repetidas dentro de un lado; sin colisión de columnas no clave.
5. `calculate`: profundidad ≤ 5; operandos numéricos; `scale` presente si `type=decimal`.
6. `outputs`: datasets y columnas existen; `sheet_name` válidos y únicos.
7. `normalize` (entrada, step, `compare` y columna de salida) solo sobre `string`; `into` sin colisiones; parámetros de cada limpieza válidos; `date_formats` y `number_format` dentro de allowlist.
8. `limits.max_rows` ≤ límite global.
9. `union`: esquemas compatibles; `multiple.source_column` sin colisión.

Si `inputs` y `steps` son estructuralmente válidos, sus reglas semánticas (p. ej. `union` con estructuras distintas) se validan y se informan junto con los errores de `outputs`/`summary` aunque estos falten. `message_es` nunca muestra nombres JSON crudos: usa la tabla `FIELD_LABELS` de `admin_messages.py` (p. ej. `steps` → «Combinaciones», `outputs` → «Salidas», `file_basename` → «Nombre del archivo de salida»); solo repite el nombre de un campo no permitido que escribió el administrador.

Cada `RecipeErrorDetail` lleva `path` con puntos e índices base 0 (`steps.2.on.0`), `code`, `message` (técnico) y `message_es` (texto para el administrador, con el `label` del paso/fuente y el encabezado de columna en lugar de ids cuando existen; nunca texto de pydantic). `core.explain_recipe_errors(data)` devuelve `[{path, code, message_es}]`. Códigos: `unknown_field`, `missing_field`, `op_not_allowed`, `invalid_value`, `duplicate_id`, `duplicate_column`, `duplicate_sheet`, `type_mismatch`, `limit_exceeded`, `unknown_dataset`, `unknown_column`, `column_collision`, `missing_scale`, `expr_too_deep`, `forward_reference`, `union_schema_mismatch`.

### 9.1 Métricas por cruce y entradas múltiples
- `unmatched_left = left_rows − matched`: incluye las filas con clave vacía, que se informan como `EMPTY_KEY_VALUES` y no en `UNMATCHED_ROWS`.
- `RunResult.metrics.joins` es una **lista** (orden de `summary.match_steps`, o todos los joins en orden de steps si no se declara) de `{step_id, label, left_rows, right_rows, output_rows, matched, unmatched_left, unmatched_right, null_key_rows, duplicates_excluded}`.
- `validate_inputs` / `run_recipe` aceptan `Path | Sequence[Path]` por entrada. `input_hashes[id]` es el sha256 del archivo (entradas simples) o de la concatenación ordenada de los hashes (múltiples), más `input_hashes["id#n"]` por archivo.
- `Issue` y `IssueDetail` llevan `file_index` (base 1) cuando la entrada es múltiple.

## 10. Receta demo completa: `demo_prestamos`

Archivo: `recipes/examples/demo_prestamos.v1.json`. **Demostrativa — `PENDIENTE_VALIDACIÓN_FUNCIONAL`.** Columnas, clave `operacion_id`, cardinalidad N:1 y la agregación son supuestos de demostración, no reglas de Banco Piano.

```json
{
  "schema_version": "1.0",
  "recipe_id": "demo_prestamos",
  "version": 1,
  "display_name": "Estadísticas de préstamos (demo)",
  "description": "Cruza ventas con turnos y resume importes por sucursal y canal. Usa datos ficticios.",
  "sector": "demo_comercial",
  "functional_validation": {
    "status": "pending",
    "note": "PENDIENTE_VALIDACIÓN_FUNCIONAL: columnas, clave de cruce, cardinalidad y agregación son ficticias y no representan reglas de Banco Piano."
  },
  "numeric": {"rounding": "half_up"},
  "limits": {"max_rows": 50000},
  "inputs": [
    {
      "id": "ventas",
      "label": "Ventas (archivo de ejemplo)",
      "help": "Exportación de ventas del día. Debe tener una hoja llamada «Ventas» con los títulos en la fila 1.",
      "example_filename": "ventas_demo_2026-11-30.xlsx",
      "required": true,
      "formats": ["xlsx"],
      "sheet": "Ventas",
      "header_row": 1,
      "period_column": "fecha",
      "columns": [
        {"name": "operacion_id", "type": "string", "required": true, "allow_null": false, "normalize": ["trim", "upper"]},
        {"name": "fecha", "type": "date", "required": true, "allow_null": false, "date_formats": ["%d/%m/%Y", "%Y-%m-%d"]},
        {"name": "sucursal", "type": "string", "required": true, "normalize": ["trim", "collapse_whitespace", "upper"]},
        {"name": "importe", "type": "decimal", "scale": 2, "decimal_separator": ",", "thousands_separator": ".", "required": true, "allow_null": false}
      ]
    },
    {
      "id": "turnos",
      "label": "Turnos (archivo de ejemplo)",
      "help": "Exportación de turnos del día. Debe tener una hoja llamada «Turnos» con los títulos en la fila 1.",
      "example_filename": "turnos_demo_2026-11-30.xlsx",
      "required": true,
      "formats": ["xlsx"],
      "sheet": "Turnos",
      "header_row": 1,
      "columns": [
        {"name": "operacion_id", "type": "string", "required": true, "allow_null": false, "normalize": ["trim", "upper"]},
        {"name": "canal", "type": "string", "required": true, "normalize": ["trim", "collapse_whitespace", "upper"]}
      ]
    }
  ],
  "steps": [
    {
      "id": "relacion", "op": "join", "description": "Asocia cada venta con su turno (demo).",
      "left": "ventas", "right": "turnos", "on": ["operacion_id"],
      "how": "left", "cardinality": "N:1",
      "on_unmatched": "report", "on_duplicate_key": "report",
      "right_columns": ["canal"]
    },
    {
      "id": "resumen", "op": "aggregate", "input": "relacion",
      "group_by": ["sucursal", "canal"],
      "measures": [
        {"fn": "count", "as": "cantidad_operaciones"},
        {"fn": "sum", "field": "importe", "as": "importe_total"}
      ]
    },
    {
      "id": "resumen_con_promedio", "op": "calculate", "input": "resumen",
      "column": "importe_promedio", "type": "decimal", "scale": 2,
      "expr": {"op": "round", "decimals": 2, "args": [
        {"op": "div", "args": [{"column": "importe_total"}, {"column": "cantidad_operaciones"}]}
      ]}
    },
    {
      "id": "control_totales", "op": "validate", "input": "resumen_con_promedio",
      "description": "El total del resumen debe coincidir con el total de ventas cargadas.",
      "severity": "blocking",
      "rules": [
        {"rule": "sum_equals", "column": "importe_total", "other_dataset": "ventas", "other_column": "importe", "tolerance": "0"}
      ]
    }
  ],
  "outputs": {
    "file_basename": "estadisticas_prestamos_demo",
    "null_label": "Sin dato",
    "sheets": [
      {
        "dataset": "control_totales",
        "sheet_name": "Resumen por sucursal",
        "columns": [
          {"source": "sucursal", "header": "Sucursal"},
          {"source": "canal", "header": "Canal"},
          {"source": "cantidad_operaciones", "header": "Cantidad de operaciones", "number_format": "#,##0"},
          {"source": "importe_total", "header": "Importe total", "number_format": "#,##0.00"},
          {"source": "importe_promedio", "header": "Importe promedio", "number_format": "#,##0.00"}
        ]
      },
      {
        "dataset": "relacion",
        "sheet_name": "Detalle de operaciones",
        "columns": [
          {"source": "operacion_id", "header": "Operación", "number_format": "@"},
          {"source": "fecha", "header": "Fecha", "number_format": "dd/mm/yyyy"},
          {"source": "sucursal", "header": "Sucursal"},
          {"source": "canal", "header": "Canal"},
          {"source": "importe", "header": "Importe", "number_format": "#,##0.00"}
        ]
      }
    ]
  },
  "summary": {"processed_input": "ventas", "match_step": "relacion"}
}
```

Comportamiento esperado (base de los fixtures de motor-recetas):
- Venta sin turno → queda en el detalle con canal «Sin dato», `UNMATCHED_ROWS` warning → ejecución `succeeded_with_warnings`.
- `operacion_id` repetido en turnos → esas filas de turnos no se usan; las ventas afectadas quedan sin canal; `DUPLICATE_KEYS` warning + `UNMATCHED_ROWS` (`reason=duplicate_key`).
- El control `sum_equals` se cumple siempre en un `left join` correcto; si falla, es un bug y bloquea.

## 11. Segunda receta (esbozo): `demo_referidos`

Objetivo: probar reutilización (criterio de aceptación 4) **sin cambiar el motor**. Todo ficticio — `PENDIENTE_VALIDACIÓN_FUNCIONAL`; en particular `documento_ficticio` es un identificador inventado: si el proceso real usa DNI/CUIL, hará falta una política de enmascaramiento en salidas e `issues.xlsx` antes de usar datos reales.

```json
{
  "schema_version": "1.0",
  "recipe_id": "demo_referidos",
  "version": 1,
  "display_name": "Programa Referidos (demo)",
  "description": "Detecta referidos duplicados y verifica si tienen alta confirmada. Usa datos ficticios.",
  "sector": "demo_comercial",
  "functional_validation": {"status": "pending", "note": "PENDIENTE_VALIDACIÓN_FUNCIONAL: fuentes, clave y política de duplicados ficticias."},
  "numeric": {"rounding": "half_up"},
  "inputs": [
    {"id": "referidos", "label": "Registro de referidos (ejemplo)", "help": "Hoja «Referidos», títulos en la fila 2.",
     "required": true, "formats": ["xlsx"], "sheet": "Referidos", "header_row": 2, "period_column": "fecha_registro",
     "columns": [
       {"name": "registro_id", "type": "string", "required": true, "allow_null": false, "normalize": ["trim"]},
       {"name": "documento_ficticio", "type": "string", "required": true, "allow_null": false, "normalize": ["digits_only", "strip_leading_zeros"]},
       {"name": "fecha_registro", "type": "date", "required": true, "date_formats": ["%d/%m/%Y"]},
       {"name": "sucursal", "type": "string", "required": true, "normalize": ["trim", "upper"]}
     ]},
    {"id": "altas", "label": "Altas confirmadas (ejemplo)", "help": "Primera hoja del archivo, títulos en la fila 1.",
     "required": true, "formats": ["xlsx"], "sheet": 0, "header_row": 1,
     "columns": [
       {"name": "documento_ficticio", "header": "Documento", "type": "string", "required": true, "allow_null": false, "normalize": ["digits_only", "strip_leading_zeros"]},
       {"name": "fecha_alta", "header": "Fecha de alta", "type": "date", "required": true, "date_formats": ["%d/%m/%Y", "%Y-%m-%d"]}
     ]}
  ],
  "steps": [
    {"id": "referidos_unicos", "op": "deduplicate", "input": "referidos", "keys": ["documento_ficticio"], "keep": "first", "report": "warning"},
    {"id": "cruce", "op": "join", "left": "referidos_unicos", "right": "altas", "on": ["documento_ficticio"],
     "how": "left", "cardinality": "1:1", "on_unmatched": "report", "on_duplicate_key": "report", "right_columns": ["fecha_alta"]},
    {"id": "por_sucursal", "op": "aggregate", "input": "cruce", "group_by": ["sucursal"],
     "measures": [{"fn": "count", "as": "referidos"}, {"fn": "count", "field": "fecha_alta", "as": "con_alta"}]}
  ],
  "outputs": {
    "file_basename": "referidos_demo", "null_label": "Sin dato",
    "sheets": [
      {"dataset": "por_sucursal", "sheet_name": "Resumen", "columns": [
        {"source": "sucursal", "header": "Sucursal"}, {"source": "referidos", "header": "Referidos", "number_format": "#,##0"},
        {"source": "con_alta", "header": "Con alta confirmada", "number_format": "#,##0"}]},
      {"dataset": "cruce", "sheet_name": "Detalle", "columns": [
        {"source": "registro_id", "header": "Registro", "number_format": "@"}, {"source": "sucursal", "header": "Sucursal"},
        {"source": "fecha_registro", "header": "Fecha de registro", "number_format": "dd/mm/yyyy"},
        {"source": "fecha_alta", "header": "Fecha de alta", "number_format": "dd/mm/yyyy"}]}
    ]
  },
  "summary": {"processed_input": "referidos", "match_step": "cruce"}
}
```

Diferencias que ejercita respecto de `demo_prestamos`: `header_row` ≠ 1, hoja por índice, `header` distinto del nombre canónico, `deduplicate`, cardinalidad `1:1`, `count` con `field`, normalizadores `digits_only`/`strip_leading_zeros`.

## 12. Versionado del contrato

- Cambios aditivos compatibles (nuevo normalizador, nuevo `number_format`, nuevo campo opcional) → `schema_version` `1.x` con ADR. Un motor `1.y` acepta recetas `1.x` con `x ≤ y`.
- Cambios de semántica o eliminaciones → `2.0`; las versiones publicadas con `1.x` siguen ejecutándose con su semántica original o se re-publican explícitamente.
