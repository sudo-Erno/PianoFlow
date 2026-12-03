# ADR-0018 — Columna fija, completar vacíos y comparar columnas (receta «Estadísticas diarias de Consumo»)

- Estado: aceptado (pedido del usuario, 2026-12-01)
- `schema_version` sigue en "1.0". Los cambios son aditivos.

## Contexto
La planilla ficticia `Estadisticas_Dummy.xlsx` arma tres informes: «Ventas por CPJ», «Foto Mediodía» y «Cierre del Día». Para lograrlo cruza CICHERO con SAC y usa datos que carga el operador.

Para reproducir esos informes al motor le faltaban tres cosas:
- quedarse con «el día del informe», que es la última `FEC.ALTA`;
- mostrar en 0 las sucursales y canales sin ventas, en lugar de «Sin dato»;
- agregar una fila «TOTAL» y cruzar contra un resultado de una sola fila.

## Decisión
1. **Step `constant`** («Agregar columna fija»): `{"op": "constant", "input", "column", "type": "string|integer|decimal|date", "scale"?, "value"}`.
   - Los literales siguen las reglas de `filter`: el decimal se escribe como texto y la fecha como `AAAA-MM-DD`.
   - Si la columna ya existe, es error de receta.
2. **Step `fill_null`** («Completar vacíos»): `{"op": "fill_null", "input", "values": {"col": valor}}`.
   - El valor tiene que ser compatible con el tipo de la columna.
   - Es una política explícita de la receta, por ejemplo «sin ventas en el día = 0», así que **no** emite observaciones.
   - No elimina filas.
3. **`filter`, condición `value_column`:** compara contra otra columna de la misma fila.
   - Solo con `eq`, `ne`, `gt`, `gte`, `lt` y `lte`.
   - Las dos columnas tienen que ser del mismo tipo.
   - Si alguna es nula, la fila no cumple la condición.
4. **Formato de salida `0.00%`.**
5. **`join` acepta un resumen (`aggregate`) como entrada.** Antes fallaba porque el resumen no tiene número de fila de origen. Ahora se completa con nulo.

## Receta `estadisticas_consumo`
- **Archivos:** está en `recipes/examples/estadisticas_consumo.json` y la genera `fixtures/synthetic/estadisticas_consumo/build_recipe.py`.
- **Entradas:**
  - CICHERO;
  - SAC;
  - «Planilla de sucursales», que completa el operador con Sucursal, Presupuesto, días hábiles del mes/transcurridos/restantes y los datos de atención de «Foto Mediodía».
- **Reglas deducidas de la planilla y verificadas contra sus cifras** (todas `PENDIENTE_VALIDACIÓN_FUNCIONAL`):
  - **Cruce:** CUIT (CICHERO) = CUIL (SAC), comparando solo dígitos.
  - **CPJ:** la `SUCURSAL` de SAC.
  - **Venta bruta:** Σ `CAP.OTORGADO`.
  - **Venta neta:** Σ (`CAP.OTORGADO` − `IMP.RETENIDO`).
  - **Día del informe:** la última `FEC.ALTA` del archivo.
  - **Recursos:** usuarios de alta distintos por canal.
  - **Plazo y tasa promedio:** promedio simple por préstamo.
  - **Proyectado:** bruta / días transcurridos × días del mes.
  - **Venta diaria para alcanzar el presupuesto:** (presupuesto − bruta) / días restantes.
- **Diferencias conocidas con la planilla de ejemplo:**
  - En «Cierre del Día» los canales salen en orden alfabético. Mantener el orden de la planilla requeriría una lista de orden.
  - Los promedios y porcentajes están redondeados: 2 decimales en importes y plazos, 4 en tasas y participaciones.
  - Una sucursal o canal sin ventas en el día figura en «Inconsistencias» como «sin coincidencia», como aviso.
  - «Ventas por Canales» y «Ventas por CAT» no se generan, porque son información del operador.
