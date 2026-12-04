# ADR-0019 — Preprocesamiento y posprocesamiento por columna

- Estado: aceptado por pedido del usuario.
- Extensión aditiva de `schema_version: "1.0"`, siguiendo ADR-0016 y ADR-0018.

## Contexto

El operador necesita elegir qué columnas limpiar y en qué momento: por ejemplo, dejar un identificador sin guiones antes del cruce y mostrar nombres en mayúsculas en el resultado. Las reglas de una columna no deben extenderse a otras columnas ni a otras hojas de salida.

## Decisión

1. El preprocesamiento usa el contrato existente `inputs[].columns[].normalize`, aplicado al leer cada columna de texto. El editor lo expone con **Preprocesar celdas**.
2. Se agrega `outputs.sheets[].columns[].normalize`, opcional y vacío por defecto. Usa la misma lista permitida de normalizadores y sus parámetros validados. Solo admite columnas de texto; aplicar limpieza a números o fechas es un error de definición ubicado en Salidas.
3. El posprocesamiento se aplica al escribir cada columna del reporte, después de los pasos de la receta y del ordenamiento de salida. No modifica datasets intermedios, claves del cruce, métricas, otras columnas que reutilizan la misma fuente ni otras hojas.
4. Un nulo sigue siendo nulo. Un texto que queda vacío se presenta con `outputs.null_label`. Si un valor no vacío queda vacío, se agrega `INVALID_VALUES`, severidad `warning`, razón `emptied_by_normalize`, `phase: "output"`, hoja, columna y cantidad. No se incluyen valores de celdas. El estado final se recalcula antes de escribir las inconsistencias.
5. Los resultados de texto siguen escribiéndose con `data_type="s"`, incluso si una sustitución genera un valor que comienza con `=`. No se ejecutan fórmulas, código ni expresiones libres.
6. El editor ofrece atajos por columna para solo números, quitar guiones, mayúsculas, minúsculas y primera letra de cada palabra, además de las limpiezas parametrizadas existentes. Se muestra el orden de aplicación y un antes/después con un ejemplo escrito por el usuario.

## Consecuencias

- Las recetas sin el campo nuevo mantienen sus valores y filas de salida.
- Se pueden usar reglas distintas para columnas y hojas que toman datos del mismo resultado.
- «Solo números» conserva el identificador como texto y mantiene los ceros iniciales; no convierte importes ni fechas a números sin separadores.
- Los pasos `normalize` y las limpiezas solo para comparar siguen disponibles para transformaciones intermedias o conservación de una columna original.
- La prueba y su vista previa muestran los valores finales del Excel, incluido el posprocesamiento. Cambiar reglas exige guardar y volver a probar.
