# ADR-0020 — Limpiezas del cruce visibles en el resultado

- Estado: aceptado (pedido del usuario, 2026-12-04).
- Extiende ADR-0016 y simplifica los controles agregados en ADR-0019.
- `schema_version` sigue en `1.0`: cambio aditivo, sin migración de recetas publicadas.

## Problema

El ejemplo del editor mostraba un identificador sin guiones, pero `join.on[].compare` limpiaba únicamente las claves temporales para comparar. El reporte conservaba los valores originales, lo que se interpretaba como una limpieza que no funcionaba. Los botones de limpiezas rápidas duplicaban las opciones de las casillas.

## Decisión

1. Cada par de claves admite `apply_to_result: true` junto a `compare`. Sin ese campo, conserva el comportamiento anterior. El serializador lo omite cuando es falso, sin cambiar la representación de las recetas anteriores.
2. La comparación, las métricas y la cardinalidad siguen usando las claves temporales limpias. La opción conserva esas mismas reglas en la clave izquierda del resultado y en la derecha cuando se incluye explícitamente. Se transforma una sola vez el valor original de cada celda, incluso en filas sin coincidencia. Las otras columnas y datasets de origen no se modifican. Los pasos posteriores sí usan el resultado limpio.
3. Un resultado de texto vacío se convierte en nulo y emite una observación informativa `INVALID_VALUES` con `reason=emptied_by_normalize`, como el paso Limpiar valores. Las claves vacías siguen informándose con `EMPTY_KEY_VALUES`.
4. La interfaz llama al panel **Limpiar las claves del cruce…** y muestra la casilla **Aplicar también la limpieza al resultado**. Al agregar la primera regla, la marca por defecto. Al editar una clave existente, respeta la elección guardada. Quitar todas las reglas elimina también la opción.
5. Las limpiezas simples se eligen únicamente mediante casillas, incluido **Quitar guiones** (preset `remove_chars` con `chars: "-"`). Se retiran los botones duplicados del editor compartido. Las reglas parametrizadas conservan sus acciones de agregar, ordenar y quitar porque admiten varias instancias. El límite del editor de claves es de diez reglas.

## Verificación

Pruebas con Excel real comprueban el valor comparado y exportado, ceros iniciales, filas sin pareja, textos vacíos, clave derecha incluida, otras columnas intactas y fuentes inmutables. Un reemplazo no idempotente comprueba que no se aplique dos veces. Las pruebas del asistente verifican guardado, recarga, casillas y compatibilidad con claves existentes; el recorrido de navegador revisa la vista previa y el Excel descargado.
