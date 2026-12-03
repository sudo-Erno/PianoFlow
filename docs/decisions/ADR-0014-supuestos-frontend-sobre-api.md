# ADR-0014 — Supuestos del frontend sobre el contrato de API

- Estado: aceptado (coordinación técnica). La API debe cumplir estos puntos o actualizar este ADR y el frontend al mismo tiempo.
- Fecha: 2026-11-30
- Complementa `docs/api-contract.md`.

1. **Errores HTTP.**
   - Todos tienen la forma `{"error": {"code", "details", "correlation_id"}}` y se agrega el header `X-Correlation-ID`.
   - El frontend nunca muestra `message`; usa `correlation_id` como `support_ref`.
2. **Uploads inválidos o vencidos.** En `410 UPLOAD_EXPIRED` y `422 UPLOAD_INVALID`, `details[].field` vale `uploads.<input_id>`. Así el frontend descarta solo ese archivo.
3. **Issues.**
   - Traen `code`, `severity`, `input_id?`, `step_id?`, `column?`, `row_ref?`, `count` y `params`.
   - `params` usa estas claves: `columns[]`, `rows[]` (opcional, solo números de fila), `expected_type`, `max_bytes` o `max_mb`, y `support_ref` en `JOB_FAILED`.
   - `params` nunca lleva valores de celdas.
4. **`GET /executions/{id}`.**
   - Incluye `inputs[]` con `input_id`, `original_filename` y `row_count`.
   - Incluye `artifacts[]` con `id`, `kind` (`report` o `issues`) y `filename`. El backend arma `filename` con el patrón de `docs/ux-flow.md`.
   - Incluye también `expires_at` y `summary` (métricas, o `null`).
5. **Estado `succeeded`.** Implica que no hay warnings. Si hubo alguno, el estado es `succeeded_with_warnings` (lo decide el backend).
6. **Validación del upload.** `upload.validation.status` puede ser `validating`, `valid`, `valid_with_warnings` o `invalid`. Si es `validating`, el frontend consulta `GET /uploads/{id}`.
7. **`GET /me`.** Incluye `dev_auth: bool`, para mostrar la franja de entorno de desarrollo.
8. **`GET /executions`.** Acepta el filtro `status=` y pagina con `next_cursor`.
9. **Descargas.** Se hacen con `fetch` enviando el header `X-Dev-User` en desarrollo, y la respuesta lleva `Content-Disposition` con el nombre del archivo.
