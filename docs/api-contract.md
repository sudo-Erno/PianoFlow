# Contrato de API v1

> Base: `/api/v1`. JSON UTF-8 salvo carga (multipart) y descargas (XLSX). Fechas ISO 8601 con zona (`2026-11-30T10:15:00-03:00`). IDs: UUID v4 (string) salvo `recipe_id` (slug de receta).
>
> Estabilidad: dentro de v1 solo cambios aditivos (campos opcionales nuevos, códigos de issue/error nuevos). El frontend debe ignorar campos desconocidos y tener un texto genérico para códigos desconocidos.
>
> Tipos `Issue`, `InputFileReport`, `Headline`: ver [`architecture.md` §4.2](architecture.md) y [`recipe-spec.md` §8](recipe-spec.md). La API los serializa tal cual los produce el motor.

## 1. Autenticación

- Desarrollo/test (ADR-0005): header `X-Dev-User: <username>` (p.ej. `op_demo`). El servidor busca el usuario en su lista ficticia; **sector y rol nunca vienen del cliente**. Sin header o usuario desconocido → `401`.
- Producción: SSO corporativo (pendiente). El contrato de recursos no cambia.

Usuarios ficticios de seed (dev/test):

| username | rol | sector |
|---|---|---|
| `op_demo` | operator | `demo_comercial` |
| `op_otro_sector` | operator | `demo_seguros` |
| `admin_demo` | admin | `demo_comercial` |
| `auditor_demo` | auditor | `demo_comercial` |
| `admin_otro_sector` | admin | `demo_seguros` |

## 2. Formato de error

```json
{
  "error": {
    "code": "UPLOAD_EXPIRED",
    "message": "El archivo cargado venció. Volvé a cargarlo.",
    "details": [{"field": "uploads.turnos", "code": "UPLOAD_EXPIRED"}],
    "correlation_id": "6f1c2b9e-1d0a-4c8e-9a51-2f0b7e3c9d10"
  }
}
```

- `message` es un texto seguro de respaldo; el frontend debe preferir su propio copy por `code`. Nunca se incluyen trazas, rutas ni SQL.
- Header `X-Correlation-ID` en todas las respuestas (se registra en logs del servidor).

| HTTP | `code` | Cuándo |
|---|---|---|
| 400 | `BAD_REQUEST` | Body/multipart mal formado |
| 401 | `UNAUTHENTICATED` | Sin identidad válida |
| 403 | `FORBIDDEN` | Identidad válida pero rol sin permiso para la **acción** (p.ej. auditor intenta ejecutar). Nunca para recursos de otro sector |
| 404 | `RECIPE_NOT_FOUND`, `UPLOAD_NOT_FOUND`, `EXECUTION_NOT_FOUND`, `ARTIFACT_NOT_FOUND` | No existe **o no es visible** para el usuario (prevención IDOR) |
| 409 | `RECIPE_VERSION_MISMATCH` | Versión pedida no publicada/vigente, o upload de otra versión |
| 409 | `IDEMPOTENCY_CONFLICT` | Misma `idempotency_key` con payload distinto |
| 410 | `UPLOAD_EXPIRED`, `EXECUTION_EXPIRED` | Binario ya eliminado por retención |
| 413 | `FILE_TOO_LARGE` | Supera `max_file_bytes` (se corta la lectura). En `POST /executions`, la suma de archivos supera `PIANOFLOW_MAX_EXECUTION_MB` (default 100): `details[0] = {field: "uploads", code: "EXECUTION_TOO_LARGE", limit_bytes, total_bytes}` |
| 413 / 422 | `RECIPE_INVALID` | Cuerpo de `/admin/*` mayor a 512 KB (413) o con más de 32 niveles de anidado (422); `details[0].code = limit_exceeded` |
| 403 | `FORBIDDEN` | También: operador/auditor en `/admin/*`, o `mode=test` sin ser admin |
| 409 | `RECIPE_VERSION_IMMUTABLE` | Editar/borrar una versión `published`/`retired` |
| 409 | `RECIPE_ID_TAKEN` | `recipe_id` ya existe. **Es global entre sectores** (enumeración aceptada en la POC) y no se libera nunca, ni al descartar el único borrador |
| 409 | `EDIT_CONFLICT` | `If-Match` distinto del hash actual del borrador. `details[0]`: `current_definition_sha256`, `updated_by_display`, `updated_at` (sin definición) |
| 409 | `DRAFT_EXISTS` | Ya hay un borrador de esa receta |
| 409 | `PUBLISH_REQUIREMENTS_NOT_MET` | `details[]`: `{field, code}` con `code` `DEFINITION_INVALID` (field `definition`), `TEST_REQUIRED` (field `test_execution`) o `CONCURRENT_PUBLISH` o `DEFINITION_CHANGED` (el borrador se editó mientras se publicaba; se reintenta tras volver a probar) |
| 409 | `TEST_IN_PROGRESS` | Descartar un borrador con una prueba en cola o corriendo |
| 422 | `RECIPE_INVALID` | Definición inválida: `details[]` = `{path, code, message_es}` (`path` con puntos y base 0: `steps.2.on.0`). Al subir/ejecutar prueba sobre un borrador inválido, y al crear con `recipe_id` inválido |
| 422 | `TOO_MANY_FILES` | Más ids que `multiple.max_files` en una entrada; `details[]`: `{field, code, max_files}` |
| 422 | `VALIDATION_ERROR` | Campos inválidos (input_id desconocido, etc.) |
| 422 | `INPUT_MISSING` | Falta un upload para una entrada requerida |
| 422 | `UPLOAD_INVALID` | Un upload tiene validación `invalid` |
| 429 | `TOO_MANY_ACTIVE_EXECUTIONS` | Supera ejecuciones activas por usuario (`Retry-After`) |
| 429 | `TOO_MANY_ACTIVE_UPLOADS` | Supera cargas vigentes por usuario (`PIANOFLOW_MAX_ACTIVE_UPLOADS_PER_USER`, default 20; `Retry-After`) |
| 503 | `QUEUE_UNAVAILABLE` | No se pudo encolar (la ejecución queda `failed/JOB_FAILED`) |
| 500 | `INTERNAL_ERROR` | Error inesperado (solo `correlation_id`) |

## 3. Identidad

### `GET /api/v1/me`

```json
200
{
  "user_id": "0b8e5d0c-3c1e-4f6e-9a7c-5d2f1e8a4b11",
  "username": "op_demo",
  "display_name": "Operadora Demo",
  "role": "operator",
  "sector": {"code": "demo_comercial", "name": "Comercial (demo)"},
  "permissions": ["recipes:read", "executions:create", "executions:read_own"],
  "environment": "development",
  "dev_auth": true
}
```

## 4. Catálogo de recetas

### `GET /api/v1/recipes?q=prestamos`

Solo versiones **publicadas vigentes** de recetas del sector del usuario. `q` filtra por `display_name`/`description` (sin distinción de mayúsculas/acentos).

```json
200
{
  "items": [
    {
      "recipe_id": "demo_prestamos",
      "version": 1,
      "display_name": "Estadísticas de préstamos (demo)",
      "description": "Cruza ventas con turnos y resume importes por sucursal y canal. Usa datos ficticios.",
      "sector": {"code": "demo_comercial", "name": "Comercial (demo)"},
      "functional_validation_status": "pending",
      "input_count": 2,
      "last_execution": {
        "execution_id": "9d3a7c1e-52b4-4f0a-8e6d-1c2b3a4d5e6f",
        "status": "succeeded_with_warnings",
        "finished_at": "2026-11-30T09:42:10-03:00"
      }
    }
  ]
}
```

`last_execution`: última ejecución **del usuario** para esa receta, o `null`.

### `GET /api/v1/recipes/{recipe_id}`

Devuelve la versión publicada vigente (o `?version=N` si está publicada). No expone `steps` ni JSON de receta a operadores.

```json
200
{
  "recipe_id": "demo_prestamos",
  "version": 1,
  "display_name": "Estadísticas de préstamos (demo)",
  "description": "Cruza ventas con turnos y resume importes por sucursal y canal. Usa datos ficticios.",
  "sector": {"code": "demo_comercial", "name": "Comercial (demo)"},
  "functional_validation": {"status": "pending", "note": "PENDIENTE_VALIDACIÓN_FUNCIONAL: ..."},
  "published_at": "2026-11-30T08:00:00-03:00",
  "inputs": [
    {
      "input_id": "ventas",
      "label": "Ventas (archivo de ejemplo)",
      "help": "Exportación de ventas del día. Debe tener una hoja llamada «Ventas» con los títulos en la fila 1.",
      "example_filename": "ventas_demo_2026-11-30.xlsx",
      "required": true,
      "formats": ["xlsx"],
      "accept": ".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      "max_size_bytes": 20971520,
      "multiple": null,
      "sheet_hint": "Ventas",
      "header_row": 1,
      "expected_columns": [
        {"header": "operacion_id", "required": true, "type": "string"},
        {"header": "fecha", "required": true, "type": "date"},
        {"header": "sucursal", "required": true, "type": "string"},
        {"header": "importe", "required": true, "type": "decimal"}
      ]
    },
    {
      "input_id": "turnos",
      "label": "Turnos (archivo de ejemplo)",
      "help": "Exportación de turnos del día. Debe tener una hoja llamada «Turnos» con los títulos en la fila 1.",
      "example_filename": "turnos_demo_2026-11-30.xlsx",
      "required": true,
      "formats": ["xlsx"],
      "accept": ".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      "max_size_bytes": 20971520,
      "sheet_hint": "Turnos",
      "header_row": 1,
      "expected_columns": [
        {"header": "operacion_id", "required": true, "type": "string"},
        {"header": "canal", "required": true, "type": "string"}
      ]
    }
  ]
}
```

`multiple` es `null` (un archivo) o `{"max_files": N}`: el wizard muestra una zona que acepta de 1 a N archivos de la misma estructura. `sheet_hint` es `null` si la receta usa índice; en ese caso `sheet_index` indica la posición (0 = primera hoja visible).

## 5. Cargas

### `POST /api/v1/uploads` (multipart/form-data)

| Campo | Req. | Descripción |
|---|---|---|
| `recipe_id` | sí | |
| `recipe_version` | no | Default: versión publicada vigente. Queda fijada en el upload |
| `input_id` | sí | Debe existir en la receta |
| `mode` | no | `test`: sube contra un **borrador** (`recipe_version` obligatorio; solo admin del sector; otro rol `403`; borrador inválido `422 RECIPE_INVALID`; versión no borrador `409 RECIPE_VERSION_MISMATCH`). Sin `mode`, un borrador no existe para el usuario (`404`) |
| `file` | sí | El nombre original se sanea (solo para mostrar); nunca se usa como path |

Comportamiento:
- Lectura en streaming; si supera `max_file_bytes` → `413 FILE_TOO_LARGE` y no se guarda nada.
- Cualquier otro problema del archivo **no** es error HTTP: `201` con `validation.status = "invalid"` y sus issues. Si es `FILE_NOT_XLSX`, el binario se borra de inmediato.
- Reemplazar un archivo = nuevo upload; el anterior vence por retención (no se borra resultado alguno).
- `validation.status` puede ser en el futuro `"validating"` (validación asíncrona); el frontend debe tolerarlo consultando `GET /uploads/{id}`.

```json
201
{
  "upload_id": "3e2a8c4b-7f1d-4b5e-9c0a-6d8e2f1a3b4c",
  "recipe_id": "demo_prestamos",
  "recipe_version": 1,
  "input_id": "ventas",
  "original_filename": "ventas_demo_2026-11-30.xlsx",
  "size_bytes": 18234,
  "sha256": "9f2c...e41a",
  "created_at": "2026-11-30T10:05:12-03:00",
  "expires_at": "2026-12-01T10:05:12-03:00",
  "validation": {
    "input_id": "ventas",
    "status": "valid_with_warnings",
    "sheet_name": "Ventas",
    "row_count": 120,
    "empty_rows_skipped": 2,
    "detected_columns": ["operacion_id", "fecha", "sucursal", "importe", "observaciones"],
    "period": {"date_from": "2026-11-30", "date_to": "2026-11-30"},
    "issues": [
      {"code": "INVALID_VALUES", "severity": "warning", "input_id": "ventas", "step_id": null,
       "column": "sucursal", "row_ref": 14, "count": 1, "params": {"reason": "type", "expected_type": "string"}}
    ]
  }
}
```

Ejemplo inválido (`201`):

```json
{
  "upload_id": "a1b2c3d4-0000-4000-8000-000000000001",
  "recipe_id": "demo_prestamos", "recipe_version": 1, "input_id": "turnos",
  "original_filename": "turnos.xlsx", "size_bytes": 9012, "sha256": "11ab...90cd",
  "created_at": "2026-11-30T10:06:00-03:00", "expires_at": "2026-12-01T10:06:00-03:00",
  "validation": {
    "input_id": "turnos", "status": "invalid", "sheet_name": "Turnos", "row_count": null,
    "empty_rows_skipped": 0, "detected_columns": ["operacion_id", "sucursal"], "period": null,
    "issues": [
      {"code": "MISSING_COLUMNS", "severity": "blocking", "input_id": "turnos", "step_id": null,
       "column": null, "row_ref": null, "count": 1, "params": {"columns": ["canal"]}}
    ]
  }
}
```

### `GET /api/v1/uploads/{upload_id}`

Mismo cuerpo que la respuesta de creación más `"upload_status": "active" | "expired"`. Solo el dueño (otro usuario → `404`). Usar un upload vencido en una ejecución → `410 UPLOAD_EXPIRED`.

## 6. Ejecuciones

Estados: `queued` → `running` → `succeeded` | `succeeded_with_warnings` | `failed`; cualquier terminal → `expired` (artefactos eliminados por retención). También `queued` → `failed` (no se pudo encolar o timeout). Terminales: `succeeded`, `succeeded_with_warnings`, `failed`, `expired`. **Ningún estado significa «resultado aprobado»** (ADR-0011).

### `POST /api/v1/executions`

```json
{
  "recipe_id": "demo_prestamos",
  "recipe_version": 1,
  "uploads": {
    "ventas": "3e2a8c4b-7f1d-4b5e-9c0a-6d8e2f1a3b4c",
    "turnos": "7c6d5e4f-3a2b-4c1d-8e9f-0a1b2c3d4e5f"
  },
  "idempotency_key": "b7f0c2a6-9e1d-4d3c-8a5b-2f6e1c0d9a87"
}
```

- `uploads`: `{input_id: upload_id | [upload_id, ...]}`. Una lista solo se admite si la entrada tiene `multiple` (si no, `422 VALIDATION_ERROR`, `details[].code = multiple_not_allowed`); el orden de la lista es el orden de apilado, sin repetidos (`duplicate_upload`) y con a lo sumo `max_files` (`422 TOO_MANY_FILES`). Un string en una entrada múltiple equivale a una lista de uno. Para listas, `details[].field` es `uploads.<input_id>[<i>]`.
- `mode` (opcional): `"run"` (default) o `"test"`. `test` ejecuta un **borrador** (`recipe_version` = su versión) y solo lo puede pedir un admin del sector (otro rol: `403`; versión no borrador: `409 RECIPE_VERSION_MISMATCH`; borrador inválido: `422 RECIPE_INVALID`). Los uploads deben haberse hecho con `mode=test` y **después** de la última edición del borrador (si no: `409 RECIPE_VERSION_MISMATCH`). La ejecución queda con `is_test=true` y el `definition_sha256` del borrador.
- `idempotency_key`: UUID generado por el cliente **por intención de procesar** (se genera al entrar al paso 3 y se reutiliza en reintentos/dobles clics).
- Misma clave + mismo payload (mismo usuario) → `200` con la ejecución existente. Misma clave + payload distinto → `409 IDEMPOTENCY_CONFLICT`. Las claves se guardan por usuario, sin vencimiento en la POC.
- `recipe_version` es **obligatorio** (la ejecución referencia la versión exacta, CLAUDE.md §5); si falta, `422 VALIDATION_ERROR`; si no es la versión publicada vigente, `409 RECIPE_VERSION_MISMATCH`.
- Validaciones: receta visible y publicada; cada upload del usuario, misma receta/versión/`input_id`, no vencido (`410`), no `invalid` (`422 UPLOAD_INVALID`); entradas requeridas completas (`422 INPUT_MISSING`); límite de activas (`429`).
- Un mismo upload puede usarse en varias ejecuciones mientras no venza («Ejecutar nuevamente»).

```json
202
Location: /api/v1/executions/5b1e9a2c-4d3f-4e6a-9b8c-7d0e1f2a3b4c
{
  "execution_id": "5b1e9a2c-4d3f-4e6a-9b8c-7d0e1f2a3b4c",
  "status": "queued",
  "created_at": "2026-11-30T10:07:30-03:00"
}
```

### `GET /api/v1/executions/{execution_id}`

Header `Retry-After: 2` mientras no sea terminal (sugerencia de polling).

```json
200
{
  "execution_id": "5b1e9a2c-4d3f-4e6a-9b8c-7d0e1f2a3b4c",
  "recipe": {"recipe_id": "demo_prestamos", "version": 1, "display_name": "Estadísticas de préstamos (demo)",
             "functional_validation_status": "pending"},
  "status": "succeeded_with_warnings",
  "requested_by": {"user_id": "0b8e5d0c-3c1e-4f6e-9a7c-5d2f1e8a4b11", "display_name": "Operadora Demo"},
  "sector": {"code": "demo_comercial", "name": "Comercial (demo)"},
  "created_at": "2026-11-30T10:07:30-03:00",
  "started_at": "2026-11-30T10:07:31-03:00",
  "finished_at": "2026-11-30T10:07:36-03:00",
  "expires_at": "2026-12-07T10:07:36-03:00",
  "period": {"date_from": "2026-11-30", "date_to": "2026-11-30"},
  "is_test": false,
  "inputs": [
    {"input_id": "ventas", "position": 1, "label": "Ventas (archivo de ejemplo)", "upload_id": "3e2a8c4b-7f1d-4b5e-9c0a-6d8e2f1a3b4c",
     "original_filename": "ventas_demo_2026-11-30.xlsx", "sha256": "9f2c...e41a", "size_bytes": 18234, "row_count": 120},
    {"input_id": "turnos", "position": 1, "label": "Turnos (archivo de ejemplo)", "upload_id": "7c6d5e4f-3a2b-4c1d-8e9f-0a1b2c3d4e5f",
     "original_filename": "turnos_demo_2026-11-30.xlsx", "sha256": "44d1...0b7e", "size_bytes": 9120, "row_count": 110}
  ],
  "summary": {
    "processed": 120, "matched": 108, "unmatched": 12, "duplicates": 0, "excluded": 0,
    "output_rows": {"Resumen por sucursal": 9, "Detalle de operaciones": 120},
    "joins": [
      {"step_id": "relacion", "label": "Cruce con turnos", "left_rows": 120, "right_rows": 110, "output_rows": 120,
       "matched": 108, "unmatched_left": 12, "unmatched_right": 2, "null_key_rows": 0, "duplicates_excluded": 0}
    ]
  },
  "issues": [
    {"code": "UNMATCHED_ROWS", "severity": "warning", "input_id": null, "step_id": "relacion",
     "column": "operacion_id", "row_ref": 7, "count": 12, "params": {"side": "left"}},
    {"code": "UNMATCHED_ROWS", "severity": "info", "input_id": null, "step_id": "relacion",
     "column": "operacion_id", "row_ref": 31, "count": 2, "params": {"side": "right"}}
  ],
  "artifacts": [
    {"artifact_id": "c0ffee00-1111-4222-8333-444455556666", "kind": "report",
     "filename": "estadisticas_prestamos_demo_2026-11-30_20261130-1007.xlsx",
     "media_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "size_bytes": 15872},
    {"artifact_id": "c0ffee00-7777-4888-9999-aaaabbbbcccc", "kind": "issues",
     "filename": "inconsistencias_estadisticas_prestamos_demo_2026-11-30_20261130-1007.xlsx",
     "media_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "size_bytes": 9344}
  ]
}
```

- `inputs[]` tiene **una fila por archivo**: una entrada múltiple aparece varias veces con `position` 1..N en el orden de apilado (`original_filename` de cada archivo). `is_test` es `true` solo para pruebas de borradores. `summary.joins` (aditivo) = `metrics.joins` del motor, un objeto por cruce informado (ver `recipe-spec.md`); falta si el motor no lo da.
- `summary` = `Headline` del motor (`null` si falló antes de procesar). `issues` = issues agregados del motor (más `JOB_FAILED`/`EXECUTION_EXPIRED` del sistema).
- `failed`: `artifacts` contiene solo `issues` si el motor llegó a generarlo; `issues` incluye al menos un `blocking`.
- `expired`: `artifacts: []`, `issues` incluye `EXECUTION_EXPIRED`; métricas y metadatos se conservan.
- El artefacto `manifest` no se expone (queda para soporte/auditoría).
- Período: el de `summary.processed_input` si se pudo determinar; si no, `null`.

### `GET /api/v1/executions?status=&recipe_id=&mode=&page_size=20&cursor=`

Operador: propias. Admin/auditor: del sector. Las pruebas de borradores **no** aparecen por defecto (`mode=run`); `mode=test` las lista y es solo para admin (otro rol: `403`). Cada item incluye `is_test`. Orden `created_at` descendente. `cursor` opaco.

```json
200
{
  "items": [
    {"execution_id": "5b1e9a2c-4d3f-4e6a-9b8c-7d0e1f2a3b4c", "recipe_id": "demo_prestamos", "recipe_version": 1,
     "display_name": "Estadísticas de préstamos (demo)", "status": "succeeded_with_warnings",
     "requested_by": {"user_id": "0b8e5d0c-3c1e-4f6e-9a7c-5d2f1e8a4b11", "display_name": "Operadora Demo"},
     "created_at": "2026-11-30T10:07:30-03:00", "finished_at": "2026-11-30T10:07:36-03:00",
     "period": {"date_from": "2026-11-30", "date_to": "2026-11-30"},
     "can_download": true}
  ],
  "next_cursor": null
}
```

### `GET /api/v1/executions/{execution_id}/artifacts/{artifact_id}`

- Autoriza ejecución **y** artefacto (pertenencia + rol). `200` binario con:
  - `Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`
  - `Content-Disposition: attachment; filename="..."; filename*=UTF-8''...`
  - `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`
- Nombre: `{file_basename}_{período}_{AAAAMMDD-HHMM}.xlsx` y `inconsistencias_{file_basename}_{período}_{AAAAMMDD-HHMM}.xlsx`. Período: `AAAA-MM-DD` o `AAAA-MM-DD_a_AAAA-MM-DD`; se omite si es `null`. Hora en `America/Argentina/Buenos_Aires`, de `finished_at`.
- Vencido → `410 EXECUTION_EXPIRED`. Cada descarga genera `audit_event` `artifact.downloaded`.

### `GET /api/v1/executions/{execution_id}/artifacts/{artifact_id}/preview`

Vista paginada de los valores del Excel generado, para consultar el resultado de una prueba dentro del editor. Usa los mismos permisos de ejecución, propietario, rol y artefacto que la descarga; no habilita acceso adicional a datos.

Parámetros: `sheet` (nombre de hoja, opcional; predeterminada la primera), `offset` (filas de datos que se omiten, desde 0, máximo 1.000.000), `page_size` (1–100, predeterminado 50). La primera fila del Excel se interpreta como encabezado.

```json
{
  "artifact_id": "…", "kind": "report",
  "sheets": ["Resumen", "Detalle"], "sheet": "Resumen",
  "columns": ["Código", "Importe"], "rows": [["000123", "1.234,50"]],
  "offset": 0, "page_size": 50, "has_more": false,
  "truncated_columns": false, "truncated_cells": false
}
```

- Los valores se devuelven como texto para conservar ceros iniciales y los formatos básicos del archivo. No se evalúan fórmulas. Los números de fila de Excel se calculan como `offset + índice de fila + 2`.
- Recorre secuencialmente la hoja hasta la página solicitada y una fila adicional para determinar `has_more`, sin contar el libro entero. Devuelve únicamente esa página. Lectura en modo de solo lectura, con el límite compartido de concurrencia de validación.
- Respuesta JSON con `Cache-Control: no-store` y `X-Content-Type-Options: nosniff`, sin `Content-Disposition`. No se registra una descarga al consultar una vista previa.
- Hasta 200 columnas y 500 caracteres por celda. `truncated_columns` y `truncated_cells` avisan de los recortes para que la UI los comunique. La descarga conserva el archivo completo.
- Mismos `401/403/404/410` que la descarga. `422 VALIDATION_ERROR` para parámetros fuera de rango, `SHEET_NOT_FOUND` para una hoja inexistente y `PREVIEW_UNAVAILABLE` para un Excel que no puede leerse. Sin trazas, rutas ni contenido de celdas en los errores.

## 7. Salud

`GET /api/v1/health` (sin auth): `{"status": "ok"}`. `GET /api/v1/health/ready` verifica DB (y Redis si `rq`): `200`/`503`. Sin detalles internos.

## 8. Administración de recetas (ADR-0015 §2 y §5)

Prefijo `/api/v1/admin/recipes`. Requiere el permiso **`recipes:admin`** (operadores y administradores, ADR-0017; auditor: `403`; sin identidad: `401`). El sector de la receta lo fija el servidor; una receta de otro sector responde `404 RECIPE_NOT_FOUND` en todos los endpoints. `version` y `sector` del cuerpo se **ignoran**: el servidor los asigna y reescribe la definición guardada. Cuerpos: `{"definition": {...}}`, salvo la inspección de muestras que usa multipart. `recipe_id` (slug `^[a-z][a-z0-9_]{2,63}$`) es único global.

`multiple.max_files` de una entrada no puede superar `PIANOFLOW_MAX_ACTIVE_UPLOADS_PER_USER` (default 20): es error de validación `inputs.N.multiple.max_files` (`limit_exceeded`) en `validate`, en la vista, al probar y al publicar. Límites de cuerpo: 512 KB y 32 niveles de anidado en `POST/PUT /admin/*`, excepto `POST /admin/recipes/inspect-excel`, que usa el límite de bytes de carga y no se interpreta como JSON.

Un borrador puede guardarse **incompleto o inválido** (alcanza con un objeto con `recipe_id` coherente, máx. 512 KB); probar y publicar exigen definición válida.

**Vista de versión** (respuesta de GET/POST/PUT/publish/retire; header `ETag: "<definition_sha256>"`):

```json
{
  "recipe_id": "mi_prestamos", "version": 1, "status": "draft", "source": "admin",
  "display_name": "Mi proceso (demo)",
  "definition": {"...": "..."}, "definition_sha256": "ab12...ef",
  "created_by": {"user_id": "…", "display_name": "Administrador Demo"},
  "created_at": "2026-11-30T10:00:00-03:00", "updated_at": "2026-11-30T10:05:00-03:00",
  "published_at": null, "published_by": null,
  "validation": {"valid": false, "errors": [
    {"path": "steps.0.left", "code": "unknown_dataset", "message_es": "El paso «Cruce con turnos» usa …"}]},
  "last_test": {"execution_id": "…", "status": "succeeded", "finished_at": "…", "matches_current_definition": true},
  "can_publish": false,
  "inputs": null
}
```

- `path`: string con puntos, índices base 0 (`steps.2.on.0`). `message_es` en español para el admin, nunca trazas.
- `last_test`: última prueba de esa versión (`null` si no hay); `matches_current_definition` es `false` si el borrador se editó después.
- `can_publish`: definición válida + prueba exitosa del hash actual hecha por un admin del sector.
- `inputs`: si la definición es válida, mismo formato que `inputs[]` de `GET /recipes/{id}` (para armar la pantalla de prueba, incluye `multiple`); si no, `null`.

| Método y ruta | Cuerpo / headers | Respuesta y errores |
|---|---|---|
| `GET /admin/recipes` | | `200 {"items": [{recipe_id, display_name, sector, versions: [{version, status, source, display_name, definition_sha256, created_by, created_at, updated_at, published_at, published_by}]}]}` (versiones de mayor a menor) |
| `POST /admin/recipes` | `{definition}` | `201` vista de la versión 1 (`draft`), `Location`. `409 RECIPE_ID_TAKEN`; `422 RECIPE_INVALID` (cuerpo no objeto o `recipe_id` inválido) |
| `GET /admin/recipes/{id}/versions/{v}` | | `200` vista (cualquier estado; las seed incluidas) |
| `PUT /admin/recipes/{id}/versions/{v}` | `{definition}`; header **`If-Match: <definition_sha256>`** (con o sin comillas) | `200` vista con `validation` y nuevo `definition_sha256`. Sin `If-Match`: `422 VALIDATION_ERROR` (`field: "If-Match"`). Hash distinto: `409 EDIT_CONFLICT`. No borrador: `409 RECIPE_VERSION_IMMUTABLE`. `recipe_id` distinto del de la ruta: `422 RECIPE_INVALID` (`immutable`) |
| `POST /admin/recipes/{id}/versions` | opcional `{"from_version": n}` (default: última publicada, o la última) | `201` nuevo `draft` (v = máx + 1), `Location`. `409 DRAFT_EXISTS` |
| `POST /admin/recipes/validate` | `{definition}` | `200 {"valid": bool, "errors": [{path, code, message_es}]}`. No guarda nada |
| `POST /admin/recipes/inspect-excel` | multipart: `file`, opcionales `sheet` y `header_row` (entero ≥ 1) | `200` hojas, encabezados y muestra de valores; ver detalle abajo. No requiere una receta guardada |
| `DELETE /admin/recipes/{id}/versions/{v}` | | `204`, **borrado lógico** (ADR-0015 §5.7): la versión pasa a `discarded` (oculta: GET/PUT/publish → `404`), se borran los binarios de sus pruebas y las ejecuciones de prueba pasan a `expired`; las filas se conservan. El `recipe_id` **no** se libera. Repetir es idempotente (`204`). `409 RECIPE_VERSION_IMMUTABLE` si es `published`/`retired`; `409 TEST_IN_PROGRESS` |
| `POST /admin/recipes/{id}/versions/{v}/publish` | | `200` vista (`published`); la publicada anterior pasa a `retired` en la misma transacción. Repetir es idempotente (`200`). `409 PUBLISH_REQUIREMENTS_NOT_MET` (ver tabla de errores); retirada: `409 RECIPE_VERSION_IMMUTABLE` |
| `POST /admin/recipes/{id}/versions/{v}/retire` | | `200` vista (`retired`); repetir es idempotente. Si es borrador: `409 RECIPE_VERSION_MISMATCH` |

**Pruebas de borradores**: se usan `POST /uploads` y `POST /executions` con `mode=test` (ver §5 y §6); solo admin del sector; se excluyen del historial del operador y del catálogo. Si el borrador se edita, el hash cambia: las cargas previas se rechazan (`409 RECIPE_VERSION_MISMATCH`) y la prueba anterior deja de habilitar la publicación. Si el borrador cambia entre el alta de la prueba y su corrida, la prueba falla (`JOB_FAILED`).

**Auditoría** (`audit_events`, solo ids y hashes; `recipe.published` incluye `test_execution_id`): `recipe.created`, `recipe.draft_updated`, `recipe.draft_discarded`, `recipe.test_executed`, `recipe.published`, `recipe.retired`.

Una versión `published` o `retired` no se edita ni se borra nunca (`409 RECIPE_VERSION_IMMUTABLE`; además lo impide el trigger de la migración 0002).

### Inspección de Excel de muestra

`POST /api/v1/admin/recipes/inspect-excel` acepta un `.xlsx` por solicitud. Sin `sheet`, lista las hojas reales del libro (incluidas las ocultas, identificadas como tales). Con `sheet` y `header_row`, lee los encabezados en esa fila y hasta cinco filas siguientes. `sheet` es el nombre exacto seleccionado de la primera respuesta; no se infieren encabezados ni equivalencias de columnas.

```json
{
  "filename": "ventas.xlsx",
  "sheets": [{"name": "Portada", "index": 0, "hidden": false}, {"name": "Ventas", "index": 1, "hidden": false}],
  "sheet": "Ventas",
  "header_row": 3,
  "columns": [{"header": "Operación", "letter": "A", "selectable": true, "reason": null, "sample": ["000123"]}],
  "blank_headers": ["B"]
}
```

- Sin lectura de encabezados: `columns` y `blank_headers` vacíos. Una fila sin títulos también devuelve listas vacías para permitir elegir otra fila.
- Los títulos repetidos según la normalización del lector tienen `selectable: false, reason: "duplicate"` en todas sus apariciones; los títulos demasiado largos o con caracteres de control tienen `reason: "invalid"`. Las columnas sin título se informan por letra y no se pueden elegir.
- Los valores de muestra son textos de hasta 120 caracteres. No se evalúan fórmulas. El frontend incorpora las nuevas columnas como texto y permite elegir sus tipos; al actualizar, conserva la configuración de las columnas existentes con el mismo encabezado normalizado.
- Respuesta `Cache-Control: no-store`. Usa archivos temporales que se eliminan al finalizar, sin crear registros `uploads`, persistir muestras ni registrar valores de celdas. Reutiliza los controles de contenedor XLSX y el límite de concurrencia de validación.
- `401/403` por identidad/permisos; `413 FILE_TOO_LARGE` por bytes; `422 FILE_NOT_XLSX`, `FILE_HAS_MACROS`, `FILE_CORRUPT`, `TOO_MANY_SHEETS`, `TOO_MANY_COLUMNS` (encabezados fuera de las primeras 200 columnas), `SHEET_NOT_FOUND`, `HEADER_NOT_FOUND` o `VALIDATION_ERROR` según el caso.
- La configuración seleccionada se guarda en los campos existentes de la receta (`inputs[].sheet`, `header_row`, `columns`). Los archivos y las vistas previas solo se conservan en memoria durante la sesión del editor; probar y ejecutar siguen usando sus cargas independientes.

## 9. Modelo de datos (PostgreSQL; compatible SQLite para dev/tests)

Convenciones: PK `uuid` (`CHAR(36)` en SQLite); timestamps `timestamptz` en UTC; JSON = `JSONB` en PostgreSQL / `JSON` en SQLite; enums como `VARCHAR` + `CHECK` (portables). Migraciones Alembic revisables, una por cambio, con `downgrade`.

### `sectors`
`id uuid PK` · `code varchar(64) UNIQUE NOT NULL` · `name varchar(120) NOT NULL` · `created_at`.

### `users`
`id uuid PK` · `username varchar(64) UNIQUE NOT NULL` · `external_subject varchar(255) UNIQUE NULL` (SSO futuro) · `display_name varchar(120) NOT NULL` · `role varchar(16) NOT NULL CHECK (role IN ('operator','admin','auditor'))` · `sector_id FK sectors NOT NULL` · `is_active bool NOT NULL DEFAULT true` · `created_at`.
Índice: `(sector_id)`.

### `recipes`
`id uuid PK` · `recipe_key varchar(64) UNIQUE NOT NULL` (= `recipe_id` del JSON) · `sector_id FK NOT NULL` · `display_name varchar(80) NOT NULL` · `created_at`.
Índice: `(sector_id)`.

### `recipe_versions`
`id uuid PK` · `recipe_id FK recipes NOT NULL` · `version int NOT NULL CHECK (version >= 1)` · `schema_version varchar(8) NOT NULL` · `definition JSONB NOT NULL` · `definition_sha256 char(64) NOT NULL` · `status varchar(16) NOT NULL CHECK (status IN ('draft','published','retired','discarded'))` (`discarded`: migración 0005, borrado lógico terminal e inmutable) · `source varchar(16) NOT NULL CHECK (source IN ('seed','admin'))` · `created_by FK users NULL` · `created_at` · `updated_at NULL` (migración 0004; NULL en seed) · `published_by FK users NULL` · `published_at NULL`.
Constraints: `UNIQUE (recipe_id, version)`; `CHECK (status = 'draft' OR published_at IS NOT NULL)`; a lo sumo una `published` por receta: índice único parcial `(recipe_id) WHERE status = 'published'` (PostgreSQL y SQLite lo soportan).
Inmutabilidad: el servicio rechaza cualquier UPDATE de `definition` si `status <> 'draft'` (test obligatorio); un trigger (migración 0002, PostgreSQL y SQLite) impide cambiar definition/recipe_id/version tras publicar, volver a `draft` y borrar versiones no `draft`.

### `uploads`
`id uuid PK` · `owner_user_id FK users NOT NULL` · `sector_id FK NOT NULL` · `recipe_version_id FK NOT NULL` · `input_id varchar(32) NOT NULL` · `original_filename varchar(255) NOT NULL` (saneado) · `storage_key varchar(80) UNIQUE NULL` (NULL tras borrar binario) · `sha256 char(64) NOT NULL` · `size_bytes bigint NOT NULL CHECK (size_bytes >= 0)` · `validation_status varchar(24) NOT NULL CHECK (IN ('valid','valid_with_warnings','invalid'))` · `validation_report JSON NOT NULL` · `row_count int NULL` · `created_at` · `expires_at NOT NULL` · `deleted_at NULL`.
Índices: `(owner_user_id, created_at DESC)`, `(expires_at) WHERE deleted_at IS NULL`.

### `executions`
`id uuid PK` · `recipe_version_id FK NOT NULL` · `owner_user_id FK NOT NULL` · `sector_id FK NOT NULL` (copiado de la receta al crear) · `status varchar(32) NOT NULL CHECK (IN ('queued','running','succeeded','succeeded_with_warnings','failed','expired'))` · `idempotency_key uuid NOT NULL` · `request_fingerprint char(64) NOT NULL` (SHA-256 del payload normalizado) · `job_id varchar(64) NULL` · `attempt int NOT NULL DEFAULT 0` · `created_at` · `started_at NULL` · `finished_at NULL` · `expires_at NULL` · `period_from date NULL` · `period_to date NULL` · `summary JSON NULL` (Headline) · `metrics JSON NULL` · `issues JSON NULL` (agregados, sin PII) · `error_code varchar(64) NULL` · `is_test bool NOT NULL DEFAULT false` · `definition_sha256 char(64) NULL` (migración 0004).
Constraints: `UNIQUE (owner_user_id, idempotency_key)`; `CHECK (finished_at IS NULL OR started_at IS NULL OR finished_at >= started_at)`.
Índices: `(owner_user_id, created_at DESC)`, `(sector_id, created_at DESC)`, `(status)`, `(recipe_version_id)`.

### `execution_inputs`
`execution_id FK NOT NULL` · `input_id varchar(32) NOT NULL` · `upload_id FK uploads NOT NULL` · `sha256 char(64) NOT NULL` (copia inmutable) · `position int NOT NULL DEFAULT 1` (base 1, orden de apilado) · PK `(execution_id, input_id, position)` (migración 0004).

### `artifacts`
`id uuid PK` · `execution_id FK NOT NULL` · `kind varchar(16) NOT NULL CHECK (IN ('report','issues','manifest'))` · `storage_key varchar(80) UNIQUE NULL` · `sha256 char(64) NOT NULL` · `size_bytes bigint NOT NULL` · `media_type varchar(100) NOT NULL` · `created_at` · `expires_at NOT NULL` · `deleted_at NULL`.
Constraints: `UNIQUE (execution_id, kind)`. Índice: `(expires_at) WHERE deleted_at IS NULL`.

### `audit_events`
`id bigint identity PK` · `occurred_at NOT NULL` · `actor_user_id FK NULL` (NULL = sistema/worker) · `sector_id FK NULL` · `event_type varchar(64) NOT NULL` · `entity_type varchar(32) NOT NULL` · `entity_id varchar(64) NOT NULL` · `data JSON NOT NULL` (sin PII ni valores de celdas: estados, códigos, hashes, recuentos) · `correlation_id varchar(64) NULL`.
Índices: `(entity_type, entity_id, occurred_at)`, `(actor_user_id, occurred_at)`, `(occurred_at)`.
Eventos mínimos: `upload.created`, `upload.purged`, `execution.created`, `execution.status_changed` (from/to), `execution.expired`, `artifact.downloaded`, `recipe_version.seeded`, `recipe_version.published`, `recipe.created`/`draft_updated`/`draft_discarded`/`test_executed`/`published`/`retired`, `auth.dev_login` (dev). Solo INSERT: triggers de DB (migración 0003) rechazan UPDATE/DELETE/TRUNCATE con independencia de los permisos del rol.

> Nota respecto de CLAUDE.md §6: `execution_files` se divide en `uploads` (insumo, existe antes de la ejecución y puede reutilizarse) y `artifacts` (salida); `execution_events` se generaliza a `audit_events` para cubrir cargas, descargas y publicación. Ver ADR-0006 y ADR-0010.
