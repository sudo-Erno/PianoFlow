# ADR-0009 — Política numérica (decimales, redondeo) y de fechas

- Estado: Aceptada como política técnica. La elección de redondeo por receta real es `PENDIENTE_VALIDACIÓN_FUNCIONAL`.

## Decisión
- Tipo `decimal` con escala fija por columna (`scale`). Representación interna sin `float64` (`pl.Decimal(38, scale)` o enteros escalados, a criterio de motor-recetas, con tests).
- Lectura: un decimal con más decimales que `scale` es **inválido** (`INVALID_VALUES`, `reason=scale_exceeded`); nunca se redondea al leer.
- Redondeo solo en `calculate` y `aggregate.mean`, con el modo declarado obligatoriamente por receta en `numeric.rounding`:
  - `half_up` (mitad se aleja de cero; = `REDONDEAR` de Excel). Recomendado para paridad con reportes manuales hechos en Excel.
  - `half_even` (bancario).
  No hay default implícito: la receta debe elegir.
- Literales decimales en recetas como string (`"0.21"`), nunca número JSON (evita binario flotante al parsear).
- Fechas: tipo `date` calendario, sin hora ni zona; se interpretan en `America/Argentina/Buenos_Aires`. Formatos de texto solo de una allowlist día-primero o ISO; ambigüedad → inválido. Timestamps del sistema en UTC en DB; se muestran en hora Argentina.
- Celdas de fórmula: se usa el valor cacheado; nunca se evalúan.

## Riesgos
- Soporte de `Decimal` en Polars tiene limitaciones (algunas operaciones/cast). motor-recetas debe cubrir con tests `sum`, `mean`, `div` y redondeo en los bordes `x.xx5`; si Polars no alcanza, usar enteros escalados (sin cambiar el contrato).
- Exportaciones reales podrían traer importes como texto con símbolos de moneda: no soportado en v1 (requeriría normalizador nuevo y ADR).

## Rollback
Política expresada en la receta: cambiarla implica nueva versión de receta, no cambio de código.

## Anexo (implementación del motor, 2026-11-30)
- **Decisión de representación**: enteros escalados. Una columna `decimal` es `Int64` con valor × 10^scale; el esquema (`ColumnType(kind, scale)`) viaja con el dataset (`app/core/dataset.py`). No se usa `pl.Decimal`. `sum`, `min`, `max`, comparaciones y joins operan sobre enteros exactos (test: 0,1 + 0,2 + 0,3 = 0,60).
- `calculate` y `aggregate.mean` convierten a `decimal.Decimal` (contexto de 60 dígitos), cuantizan con el modo de `numeric.rounding` (o `round.mode`) y vuelven a enteros escalados. La división es la única operación no exacta en general (60 dígitos antes de cuantizar). Tests en los bordes x,xx5 para `half_up` y `half_even`.
- Resultados fuera de int64 o enteros no exactos en `type: integer` → celda nula + `INVALID_VALUES` (warning, `reason=type`).
- Al escribir Excel, los decimales salen como número (openpyxl los serializa con 16 dígitos significativos; suficiente para importes < 10^13 con 2 decimales). El libro no usa strings para importes.
- Pendiente: `INVALID_VALUES reason=formula_without_value` no se detecta (la lectura `data_only` no distingue fórmula sin caché de celda vacía); una fórmula sin valor cacheado se lee como celda vacía.
