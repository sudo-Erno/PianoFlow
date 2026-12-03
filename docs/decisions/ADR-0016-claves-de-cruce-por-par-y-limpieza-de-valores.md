# ADR-0016 — Claves de cruce por par de columnas y limpieza de valores

- Estado: aceptado (pedido del usuario, 2026-11-30)
- Reemplaza la limitación de ADR-0015 por la cual las claves de cruce debían tener el mismo nombre interno en ambos lados.
- `schema_version` sigue en "1.0". Los cambios son aditivos y las recetas existentes siguen siendo válidas.

## 1. `join.on`: pares de columnas

`on` es una lista de 1 a 5 elementos. Cada elemento puede tener una de dos formas:
- `"col"`: misma columna en ambos lados. Es la forma actual y se mantiene por compatibilidad.
- `{"left": "col_izq", "right": "col_der", "compare"?: [Normalizer...]}`.

```json
{"id": "cruce_bajas", "op": "join", "left": "stock", "right": "bajas",
 "on": [{"left": "cuil", "right": "nro_documento", "compare": [{"fn": "remove_chars", "chars": "-. "}]}],
 "how": "left", "cardinality": "N:1", "on_unmatched": "report", "on_duplicate_key": "report"}
```

**Reglas:**
- `left` tiene que existir en el dataset izquierdo y `right` en el derecho, con **el mismo tipo**. Si no, es error de receta, con el `path` y el `message_es` usando los títulos visibles.
- **`compare`:** son limpiezas que se aplican **solo para comparar** las claves. Los valores originales quedan intactos en el resultado.
  - Solo admite columnas `string`.
  - Se aplica igual en ambos lados.
  - Si el valor limpio queda vacío, cuenta como clave vacía: no empareja y se informa `EMPTY_KEY_VALUES`.
- **Columnas resultantes:**
  - La clave izquierda queda en el resultado con su nombre.
  - La clave derecha (`right`) **no se agrega por defecto**. Se puede pedir explícitamente en `right_columns` si su nombre no choca con una columna de la izquierda.
  - Las demás columnas no clave siguen la regla actual: si un nombre se repite, es error de receta y no hay sufijos automáticos.
- Duplicados, faltantes y cardinalidad se evalúan sobre la **clave comparada**, es decir, después de `compare`. `DUPLICATE_KEYS` y `UNMATCHED_ROWS` mantienen su semántica.
- Métricas e issues no cambian. `params.keys` informa los nombres izquierdos.

## 2. Limpiezas (`Normalizer`) con parámetros

Un `Normalizer` puede ser un **string**, para las limpiezas sin parámetros, o un **objeto** `{"fn": ..., ...}`. Todas son literales y deterministas: no hay regex del usuario, `eval` ni expresiones.

| fn | Parámetros | Efecto | Nombre en la UI |
|---|---|---|---|
| `trim` | — | Quita espacios al inicio y al final | Quitar espacios al inicio y al final |
| `collapse_whitespace` | — | Reemplaza espacios múltiples por uno | Unificar espacios |
| `remove_spaces` (nuevo) | — | Quita todos los espacios | Quitar todos los espacios |
| `upper` / `lower` | — | Pasa a mayúsculas / minúsculas | Todo en MAYÚSCULAS / minúsculas |
| `capitalize` (nuevo) | — | Primera letra de cada palabra en mayúscula y el resto en minúscula | Primera Letra En Mayúscula |
| `strip_accents` | — | Quita acentos (á→a, ñ se conserva) | Quitar acentos |
| `strip_leading_zeros` | — | Quita ceros a la izquierda | Quitar ceros a la izquierda |
| `digits_only` | — | Deja solo los dígitos 0–9 | Dejar solo números |
| `alnum_only` (nuevo) | — | Deja solo letras y números | Dejar solo letras y números |
| `remove_chars` (nuevo) | `chars`: 1–20 caracteres imprimibles | Quita cada uno de esos caracteres | Quitar caracteres (p. ej. guiones `-`, puntos `.`, barras `/`) |
| `replace` (nuevo) | `find`: 1–50, `with`: 0–50, sin caracteres de control | Reemplazo literal de todas las apariciones | Reemplazar texto |
| `pad_left` (nuevo) | `length`: 1–50, `char`: 1 carácter imprimible (default `"0"`) | Completa a la izquierda hasta `length`; si el valor ya es más largo, no se toca | Completar a la izquierda |
| `keep_left` / `keep_right` (nuevo) | `length`: 1–200 | Conserva los primeros o últimos N caracteres | Quedarse con los primeros / últimos N caracteres |
| `empty_as_null` | — | Un texto vacío pasa a valor vacío (nulo) | Tratar texto vacío como dato faltante |

- Las limpiezas se aplican **en el orden de la lista**.
- Están permitidas en tres lugares:
  - `ColumnSpec.normalize`: al leer el archivo, como hoy.
  - El step `normalize`.
  - `join.on[].compare`.
- Tienen que ser deterministas, así que **`ñ` se conserva** con `strip_accents`. Las limpiezas `upper` y `lower` usan las reglas Unicode de Python.
- Un `fn` o un parámetro desconocido es error de receta, con un mensaje en español que nombra la limpieza.

## 3. Step `normalize` («Limpiar valores») antes o después de cualquier paso

`{"id", "op": "normalize", "label"?, "input", "columns": {"col": [Normalizer...]}, "into"?: {"col": "col_nueva"}}`

- Toma como entrada cualquier dataset anterior: una fuente o el resultado de un cruce, apilado, etc. Así se puede limpiar **antes y después** de cruzar.
- Solo admite columnas `string`.
- **`into`** (opcional): escribe el resultado en una columna **nueva** y conserva la original. Si la columna nueva ya existe, es error de receta.
- No elimina filas. Si una limpieza deja vacía una columna que antes tenía valor, emite `INVALID_VALUES` informativo con `reason=emptied_by_normalize` y el `count`, para que no quede silenciado.

## 4. Asistente (frontend)
- **«Cruzar»:**
  - Por cada clave se elige la columna de la **izquierda** y la de la **derecha** con dos selectores, mostrando los títulos visibles y el tipo.
  - Se pueden agregar hasta 5 pares (clave compuesta).
  - Opcionalmente, «Limpiar solo para comparar…» abre la misma lista de limpiezas.
  - Los selectores solo ofrecen columnas compatibles por tipo.
- **«Limpiar valores»:**
  - Es un tipo de paso nuevo en Combinaciones.
  - Se elige la fuente o el resultado de entrada, las columnas de texto y la lista ordenada de limpiezas (con parámetros cuando corresponde).
  - Opción «Guardar en una columna nueva y conservar la original».
  - Muestra una vista previa con un ejemplo de antes y después, calculada en el navegador **solo sobre un texto de ejemplo que escribe el administrador**, nunca sobre datos reales. La vista previa replica la tabla de §2 y un test verifica la paridad con el motor sobre un conjunto de ejemplos fijo.
- **«Fuentes»:** usa el mismo editor de limpiezas con parámetros (reemplaza las casillas actuales).

## Consecuencias
- Las limpiezas son una allowlist cerrada. Cualquier limpieza nueva requiere implementación y tests en el motor, en el frontend y en el test de paridad.
- `compare` evita alterar los datos del reporte cuando solo hace falta comparar. La limpieza con step `normalize` sí altera el valor, o crea una columna nueva con `into`.
