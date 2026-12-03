# ADR-0013 — Catálogo unificado de códigos de mensaje

- Estado: aceptado (coordinación técnica)
- Fecha: 2026-11-30

## Contexto

Tres documentos definen códigos en paralelo:

- `docs/recipe-spec.md`: issues que emite el **motor**.
- `docs/api-contract.md`: errores tipados de la **API** (`error.code`).
- `docs/ux-flow.md`: códigos con texto para el **operador**, incluidos los de cliente (red, sesión).

Los conjuntos no coinciden. Si no se unifican, el frontend mostraría códigos sin texto.

## Decisión

1. Hay un único espacio de códigos estables en MAYÚSCULAS_CON_GUION_BAJO. Cada código tiene un solo dueño que lo emite:

| Origen | Códigos |
|---|---|
| Motor (issues) | FILE_NOT_XLSX, FILE_TOO_LARGE, FILE_CORRUPT, FILE_HAS_MACROS, TOO_MANY_SHEETS, TOO_MANY_ROWS, TOO_MANY_FILES, SHEET_NOT_FOUND, HEADER_NOT_FOUND, MISSING_COLUMNS, EMPTY_FILE, INVALID_VALUES, EMPTY_KEY_VALUES, DUPLICATE_KEYS, UNMATCHED_ROWS, CARDINALITY_VIOLATION, ROWS_EXCLUDED, CONTROL_MISMATCH, INPUT_MISSING |
| API (error.code / estado) | JOB_FAILED, EXECUTION_EXPIRED, UPLOAD_EXPIRED, UPLOAD_INVALID, UPLOAD_NOT_FOUND, RECIPE_NOT_FOUND, RECIPE_VERSION_MISMATCH, RECIPE_INVALID, RECIPE_VERSION_IMMUTABLE, EXECUTION_NOT_FOUND, ARTIFACT_NOT_FOUND, PREVIEW_UNAVAILABLE, IDEMPOTENCY_CONFLICT, TOO_MANY_ACTIVE_EXECUTIONS, TOO_MANY_ACTIVE_UPLOADS, QUEUE_UNAVAILABLE, RECIPE_ID_TAKEN, EDIT_CONFLICT, DRAFT_EXISTS, PUBLISH_REQUIREMENTS_NOT_MET, TEST_IN_PROGRESS, TOO_MANY_FILES, VALIDATION_ERROR, BAD_REQUEST, INTERNAL_ERROR, NOT_AUTHORIZED |
| Frontend (cliente) | NETWORK_ERROR, SESSION_EXPIRED, UPLOAD_FAILED, DUPLICATE_SUBMISSION, UNKNOWN_ERROR |

2. Hay alias de UX a canónico:
   - `REQUIRED_SOURCE_MISSING` se convierte en `INPUT_MISSING`.
   - `ARTIFACT_NOT_AVAILABLE` se convierte en `ARTIFACT_NOT_FOUND` o `EXECUTION_EXPIRED`, según el caso.
   - `RESULT_WITH_OBSERVATIONS` no es un issue: es el estado de ejecución `succeeded_with_warnings`.
3. Quedan **diferidos** hasta tener la validación funcional: `WRONG_SOURCE`, `PERIOD_UNDETERMINED`, `PERIOD_MISMATCH` (PENDIENTE_VALIDACIÓN_FUNCIONAL). Detectarlos exige reglas de negocio que todavía no existen.
4. El texto para el operador vive en el frontend, en `frontend/src/messages/catalog.ts`, y sigue el tono de `docs/ux-flow.md`. Todo código sin texto se muestra como `UNKNOWN_ERROR` junto con el `support_ref`. Un test de frontend verifica que todos los códigos de la tabla tengan texto.
5. `issues.xlsx` necesita texto en español sin depender del frontend. Por eso el motor mantiene su propio mapa breve (`app/core/messages.py`) con los códigos del motor. Mantener los dos alineados es responsabilidad de QA (test de paridad de claves).

## Consecuencias

- Agregar un código nuevo obliga a tocar esta tabla, el catálogo del frontend y, si es del motor, `messages.py`.
- La paridad entre los catálogos se verifica con tests, no a mano.
