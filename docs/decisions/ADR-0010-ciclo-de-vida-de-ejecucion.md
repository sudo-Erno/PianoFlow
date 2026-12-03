# ADR-0010 — Ciclo de vida de ejecución, validación al cargar e idempotencia

- Estado: Aceptada (2026-11-30)

## Contexto
La propuesta del agente backend-api listaba estados `CREATED, UPLOADED, VALIDATING, INVALID, QUEUED, ...`. Coordinación fijó un conjunto menor. Este ADR explica dónde quedan esas etapas.

## Decisión
- La **validación ocurre por archivo al cargarlo** (`POST /uploads` → `validate_input`). Por eso no existen ejecuciones `created/uploaded/validating/invalid`: esa información vive en `uploads.validation_status` (`valid`, `valid_with_warnings`, `invalid`). Una ejecución solo se crea con todos los uploads requeridos y ninguno `invalid`.
- Estados de ejecución: `queued`, `running`, `succeeded`, `succeeded_with_warnings`, `failed`, `expired`.
  - Transiciones válidas: `queued→running`, `queued→failed`, `running→{succeeded, succeeded_with_warnings, failed}`, `{succeeded, succeeded_with_warnings, failed}→expired`.
  - Terminales: `succeeded`, `succeeded_with_warnings`, `failed`, `expired`. Toda transición se registra en `audit_events` y se aplica con `UPDATE ... WHERE status = <esperado>`.
- `run_recipe` vuelve a validar las entradas (defensa en profundidad y verificación de hash).
- Identificador: `execution_id` UUID v4 generado por el servidor.
- Idempotencia: `idempotency_key` (UUID del cliente) única por `(owner_user_id, idempotency_key)`, con `request_fingerprint` = SHA-256 del payload normalizado (`recipe_id`, `recipe_version`, uploads ordenados). Repetición idéntica → `200` con la misma ejecución; distinta → `409`.
- Límite de ejecuciones activas por usuario (`429`).
- La validación de carga es síncrona en la request pero corre en threadpool con semáforo. **Trade-off**: simplifica la UX (resultado inmediato) a costo de requests de varios segundos con archivos grandes. Si las mediciones del hito 4 superan ~5 s p95, se pasa a validación asíncrona (`validation.status = "validating"` ya reservado en el contrato) sin romper v1.
- Separación de tablas: `uploads` (insumos con ciclo de vida propio, reutilizables) y `artifacts` (salidas) en lugar de un único `execution_files`; `audit_events` general en lugar de `execution_events`.

## Consecuencias
- Pantalla 3 («Revisar y ejecutar») se alimenta de las validaciones de los uploads, sin llamada extra.

## Rollback
Agregar estados nuevos es aditivo (CHECK constraint se amplía por migración). Pasar a validación asíncrona usa el valor reservado.
