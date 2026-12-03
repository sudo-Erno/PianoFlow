# ADR-0011 — Issues con códigos estables; ejecutar no es aprobar

- Estado: Aceptada (2026-11-30)

## Decisión
1. **Issues**: toda inconsistencia es un `Issue {code, severity, input_id?, step_id?, column?, row_ref?, count, params}` con `code` de un catálogo estable (`docs/recipe-spec.md` §8) y `severity ∈ {info, warning, blocking}`.
   - El backend y el motor nunca envían texto de negocio al operador por la API; el frontend traduce `code` + `params` a copy (`docs/ux-flow.md`). El motor tiene su propio catálogo en español solo para `issues.xlsx`, alineado con ux-flow.
   - `params` no contiene valores de celdas (PII). El detalle por fila va solo en `issues.xlsx` y limitado a columnas clave.
   - Nuevos códigos son cambio aditivo; eliminar o cambiar la semántica de uno requiere ADR.
   - Nada se excluye en silencio: `filter`, `deduplicate`, `join` siempre emiten issues de lo que quitan o no emparejan.
2. **Ejecución ≠ aprobación**: `succeeded` significa «el proceso terminó y las validaciones de la receta no bloquearon», no «el resultado es correcto ni está aprobado». La UI no usa la palabra «correcto» para el estado del job; distingue validaciones aprobadas, advertencias y errores.
   - La POC no implementa aprobación/publicación de resultados. Se reserva una entidad futura `result_reviews (execution_id, reviewer_id, decision, comment, decided_at)` separada de `executions.status`, para no mezclar ambos ciclos.
   - Recetas con `functional_validation.status = "pending"` se muestran siempre con aviso de «pendiente de validación».

## Alternativas
- Mensajes armados en el backend: más simple para la UI, pero duplica copy y mezcla idioma con lógica.
- Estado `approved` dentro de `executions.status`: mezcla responsabilidades y complica transiciones.

## Rollback
No aplica; los códigos son contrato.
