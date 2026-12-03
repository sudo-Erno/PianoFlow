# Arquitectura de PianoFlow (POC)

> Estado: **propuesta aprobada por coordinación para la POC con datos sintéticos**. No es una arquitectura aprobada para producción: requiere revisión de Sistemas, Seguridad y Compliance.
>
> Documentos relacionados: [`recipe-spec.md`](recipe-spec.md) (contrato de recetas v1.0), [`api-contract.md`](api-contract.md) (API v1), [`decisions/`](decisions/) (ADR), `ux-flow.md` (copy y pantallas, a cargo de producto-ux).

## 1. Principios

1. **Monolito modular**: un solo repositorio, un solo paquete Python (`app`), un proceso API y un proceso worker que comparten código. Sin microservicios (ADR-0001).
2. **Motor puro**: `app.core` es una librería determinista que no conoce HTTP, base de datos ni colas (ADR-0002).
3. **La API nunca procesa recetas de forma síncrona**: encola y responde `202` (ADR-0004).
4. **Recetas publicadas inmutables**; cada ejecución referencia `recipe_version_id` y los SHA-256 de sus entradas (ADR-0008).
5. **Nada se descarta en silencio**: toda fila excluida, no emparejada o duplicada genera un *issue* con código estable (ADR-0011).
6. **Ejecutar ≠ aprobar**: que un job termine no significa que el resultado esté aprobado para su uso (ADR-0011).
7. **Archivos fuera de la base de datos**, con claves generadas por el servidor y retención limitada (ADR-0006).

## 2. Diagrama de componentes (textual)

```text
┌──────────────────────────── Navegador ────────────────────────────┐
│ frontend/ (Vite + React 18 + TS)                                  │
│  features/recipes  features/executions  features/admin (futuro)   │
│  api/ (cliente HTTP tipado)   copy de issues (docs/ux-flow.md)    │
└───────────────┬───────────────────────────────────────────────────┘
                │ HTTPS JSON + multipart  (/api/v1/*)
┌───────────────▼──────────────── Proceso API (uvicorn) ────────────┐
│ app.api        routers, DTOs (app.schemas), manejo de errores     │
│ app.auth       resolución de identidad (dev | SSO futuro)         │
│ app.services   catalog · uploads · executions · artifacts ·       │
│                authorization (políticas) · audit · retention      │
│ app.models     SQLAlchemy 2 (ORM)                                 │
│ app.storage    FileStorage (LocalFileStorage)                     │
│ app.workers    JobQueue (enqueue)                                 │
│ app.core       (solo load_recipe y validate_input en la API)      │
└──────┬──────────────────┬──────────────────────┬──────────────────┘
       │ SQL              │ enqueue(execution_id) │ archivos
┌──────▼──────┐   ┌───────▼────────┐    ┌────────▼─────────────────┐
│ PostgreSQL  │   │ Redis (RQ)     │    │ PIANOFLOW_STORAGE_DIR    │
│ (SQLite dev)│   │ o ThreadPool   │    │ uploads/  artifacts/     │
└──────▲──────┘   └───────┬────────┘    └────────▲─────────────────┘
       │                  │                      │
┌──────┴──────────────────▼──────── Proceso Worker ────────────────┐
│ app.workers.tasks.run_execution(execution_id)                    │
│   → app.services.executions (transiciones de estado, auditoría)  │
│   → app.core.run_recipe(recipe, {input_id: path}, out_dir)       │
│   → app.storage (registra artefactos)                            │
└──────────────────────────────────────────────────────────────────┘

app.core (sin dependencias web/infra)
  recipes/     schema.py (pydantic) · loader.py · validator.py · registry.py · executor.py
  operations/  select · rename · normalize · filter · join · aggregate ·
               deduplicate · calculate · validate   (funciones puras sobre Polars)
  excel/       checks.py (zip/macros/límites) · reader.py · writer.py
  issues.py    Issue, IssueCode, Severity
  types.py     Limits, InputFileReport, InputValidationReport, RunResult, ...
```

## 3. Módulos y límites

| Módulo | Responsabilidad | Puede importar | No puede importar |
|---|---|---|---|
| `app.core` | Esquema/validación de recetas, lectura y chequeos XLSX, operaciones, ejecución, escritura de artefactos | stdlib, `polars`, `openpyxl`, `pydantic`, `defusedxml` | `fastapi`, `starlette`, `sqlalchemy`, `redis`, `rq`, cualquier `app.*` fuera de `app.core` |
| `app.settings` | Lectura y validación de variables de entorno; falla al arrancar si la configuración es insegura | stdlib, `pydantic` | resto de `app` |
| `app.auth` | Identidad del request → `CurrentUser` (id, sector, rol). Dev auth y, a futuro, SSO | `app.settings`, `app.models` | `app.core` |
| `app.models` | Tablas SQLAlchemy 2; sin lógica de negocio | `sqlalchemy` | `fastapi`, `app.core` |
| `app.storage` | Adaptador de archivos: `put_stream`, `path_for`, `delete`, cálculo SHA-256 en streaming | stdlib | `fastapi`, `sqlalchemy` |
| `app.services` | Casos de uso: catálogo, uploads, ejecuciones, artefactos, autorización, auditoría, retención. **Único lugar donde vive la autorización por recurso** | `app.core`, `app.models`, `app.storage`, `app.workers.queue` | `fastapi` (salvo tipos de error propios) |
| `app.workers` | `JobQueue` (RQ / thread) y la tarea `run_execution` | `app.services`, `app.core`, `app.storage` | `fastapi` |
| `app.api` + `app.schemas` | Routers FastAPI, DTOs, mapeo de errores a HTTP, cabeceras de descarga | `app.services`, `app.auth` | acceso directo a `app.core` (va vía servicios) |
| `frontend/` | UI operador; traduce `IssueCode` a copy en español. Nunca ejecuta lógica de cruces | API HTTP | — |

Regla verificable: un test (`backend/tests/test_architecture.py`) recorre los imports de `app/core/**` y falla si aparece un módulo prohibido.

## 4. API pública del motor (contrato entre motor-recetas y backend-api)

Todo se exporta desde `app/core/__init__.py`. Los modelos son `pydantic.BaseModel` con `model_config = ConfigDict(frozen=True, extra="forbid")`. Los nombres y campos son **contrato**: cambiarlos requiere actualizar este documento y avisar a backend-api.

### 4.1 Funciones

```python
from collections.abc import Mapping
from pathlib import Path
from typing import Any

def load_recipe(data: Mapping[str, Any]) -> Recipe:
    """Valida esquema (recipe-spec v1.0) + reglas semánticas (referencias, tipos,
    allowlist, ciclos, colisiones de columnas). No lee archivos.
    Raises: RecipeDefinitionError (con .errors: list[RecipeErrorDetail])."""

def validate_input(
    recipe: Recipe, input_id: str, path: Path, *, limits: Limits | None = None
) -> InputFileReport:
    """Valida UN archivo contra recipe.inputs[input_id]: contenedor ZIP/macros/
    límites, hoja, fila de encabezado, columnas, tipos, nulos. Lo usa POST /uploads.
    No lanza por problemas del archivo: los informa como issues.
    Raises: KeyError si input_id no existe en la receta (error de programación)."""

def validate_inputs(
    recipe: Recipe, inputs: Mapping[str, Path], *, limits: Limits | None = None
) -> InputValidationReport:
    """validate_input para cada entrada + INPUT_MISSING por cada entrada requerida
    ausente. Entradas desconocidas en `inputs` -> ValueError."""

def run_recipe(
    recipe: Recipe,
    inputs: Mapping[str, Path],
    out_dir: Path,
    *,
    limits: Limits | None = None,
    context: RunContext | None = None,
) -> RunResult:
    """Ejecuta validate_inputs; si hay issues 'blocking' devuelve status=failed sin
    reporte. Si no, ejecuta los steps en orden y escribe en out_dir (que debe
    existir y estar vacío): report.xlsx (solo si no falló), issues.xlsx (siempre
    que sea posible) y manifest.json. Nunca modifica los archivos de entrada.
    Problemas de datos -> issues y status; NO lanza excepción.
    Excepciones inesperadas (bug, MemoryError, disco lleno) se propagan: el worker
    las convierte en JOB_FAILED."""
```

### 4.2 Tipos

```python
class Severity(StrEnum):        INFO = "info"; WARNING = "warning"; BLOCKING = "blocking"

class IssueCode(StrEnum):       # lista completa en recipe-spec.md §8
    FILE_NOT_XLSX, FILE_TOO_LARGE, FILE_CORRUPT, FILE_HAS_MACROS, EMPTY_KEY_VALUES, TOO_MANY_SHEETS, SHEET_NOT_FOUND, HEADER_NOT_FOUND,
    MISSING_COLUMNS, EMPTY_FILE, INVALID_VALUES, TOO_MANY_ROWS, INPUT_MISSING,
    DUPLICATE_KEYS, UNMATCHED_ROWS, CARDINALITY_VIOLATION, ROWS_EXCLUDED,
    CONTROL_MISMATCH, JOB_FAILED, EXECUTION_EXPIRED

Scalar = str | int | bool          # params nunca contienen valores de celdas

class Issue(BaseModel):
    code: IssueCode
    severity: Severity
    input_id: str | None = None
    step_id: str | None = None
    column: str | None = None
    row_ref: int | None = None      # nº de fila Excel (1-based) del PRIMER caso; detalle en issues.xlsx
    count: int = 1                  # cantidad de filas/casos agregados en este issue (>=1)
    params: dict[str, Scalar | list[Scalar]] = {}

class Limits(BaseModel):
    max_file_bytes: int = 20 * 1024 * 1024
    max_uncompressed_bytes: int = 200 * 1024 * 1024
    max_compression_ratio: int = 100
    max_zip_entries: int = 10_000
    max_sheets: int = 20
    max_rows_per_input: int = 200_000
    max_columns: int = 200
    max_issue_detail_rows: int = 100_000

class Period(BaseModel):
    date_from: date
    date_to: date

class FileValidationStatus(StrEnum):
    VALID = "valid"; VALID_WITH_WARNINGS = "valid_with_warnings"; INVALID = "invalid"

class InputFileReport(BaseModel):
    input_id: str
    status: FileValidationStatus    # derivado: algún blocking -> invalid; algún warning -> valid_with_warnings
    sheet_name: str | None          # hoja efectivamente leída
    row_count: int | None           # filas de datos (sin encabezado ni filas totalmente vacías)
    empty_rows_skipped: int = 0
    detected_columns: list[str] = []   # solo encabezados, nunca datos
    period: Period | None = None       # solo si la entrada declara period_column y no hubo errores en esa columna
    issues: list[Issue] = []

class InputValidationReport(BaseModel):
    recipe_id: str
    recipe_version: int
    status: FileValidationStatus
    files: dict[str, InputFileReport]
    issues: list[Issue] = []           # issues no atribuibles a un archivo (INPUT_MISSING)

class RunContext(BaseModel):
    executed_at: datetime              # tz-aware; se imprime en issues.xlsx/manifest
    execution_id: str | None = None
    timezone: str = "America/Argentina/Buenos_Aires"

class RunStatus(StrEnum):
    SUCCEEDED = "succeeded"; SUCCEEDED_WITH_WARNINGS = "succeeded_with_warnings"; FAILED = "failed"

class JoinStats(BaseModel):
    left_rows: int; right_rows: int; output_rows: int
    matched_left_rows: int; unmatched_left_rows: int; unmatched_right_rows: int
    null_key_rows: int; duplicate_key_rows: int

class Headline(BaseModel):              # métricas para la pantalla de resultados
    processed: int | None               # filas de summary.processed_input
    matched: int | None                 # de summary.match_step
    unmatched: int | None
    duplicates: int | None              # filas con clave duplicada (dedupe + joins)
    excluded: int                       # filas excluidas por filter/deduplicate
    output_rows: dict[str, int]         # por hoja del reporte

class Metrics(BaseModel):
    input_rows: dict[str, int]
    step_rows: dict[str, int]
    joins: dict[str, JoinStats]
    headline: Headline
    duration_ms: int                    # no determinista; excluido de comparaciones

class ArtifactKind(StrEnum):  REPORT = "report"; ISSUES = "issues"; MANIFEST = "manifest"

class ArtifactFile(BaseModel):
    kind: ArtifactKind
    path: Path                          # dentro de out_dir
    sha256: str
    size_bytes: int
    media_type: str

class RunResult(BaseModel):
    status: RunStatus
    recipe_id: str
    recipe_version: int
    input_hashes: dict[str, str]        # SHA-256 recalculado por el motor
    metrics: Metrics | None             # None si falló antes de leer datos
    issues: list[Issue]
    artifacts: list[ArtifactFile]

class RecipeErrorDetail(BaseModel):
    path: str          # p.ej. "steps[1].on[0]"
    code: str          # p.ej. "unknown_column", "unknown_dataset", "op_not_allowed"
    message: str       # español, para administradores (no operadores)

class RecipeDefinitionError(Exception):
    errors: list[RecipeErrorDetail]
```

### 4.3 Reglas de status

- Algún issue `blocking` → `failed` (sin `report.xlsx`).
- Sin `blocking` y algún `warning` → `succeeded_with_warnings`.
- Solo `info` o ninguno → `succeeded`.

El worker compara `RunResult.input_hashes` con los SHA-256 registrados en la carga; si difieren marca la ejecución `failed` con `JOB_FAILED` (`params.reason = "input_hash_mismatch"`).

### 4.4 Trabajo en paralelo

backend-api puede avanzar con un *fake* que implemente exactamente estas firmas (`tests/fakes/fake_engine.py`) mientras motor-recetas implementa el real. Un test de contrato compartido (`tests/contract/test_engine_contract.py`) corre contra ambos.

## 5. Flujo de datos

### 5.1 Carga y validación de un archivo

```text
UI ─POST /uploads (multipart: recipe_id, input_id, file)─► API
API: auth → autorizar receta (sector) → resolver versión publicada vigente
     → streaming a storage (corta en max_file_bytes → 413) + SHA-256
     → core.validate_input(...) en threadpool (semáforo de concurrencia)
     → persistir uploads(status, validation_report) + audit_event
     → si FILE_NOT_XLSX: borrar binario inmediatamente
◄─ 201 {upload_id, sha256, validation}
```

### 5.2 Ejecución

```text
UI ─POST /executions {recipe_id, recipe_version, uploads, idempotency_key}─► API
API: auth → idempotencia (owner, key) → autorizar receta y cada upload
     (owner = usuario, misma recipe_version, no expirado, no invalid)
     → INSERT executions(status=queued) + execution_inputs + audit (1 transacción)
     → JobQueue.enqueue(execution_id)            (después del commit)
◄─ 202 {execution_id, status: queued}
Worker: run_execution(execution_id)
     → UPDATE status queued→running (condicional; si no está queued, no-op)
     → core.run_recipe(recipe, paths, tmp_out_dir, context)
     → mover artefactos a storage, INSERT artifacts, UPDATE status terminal, audit
     → borrar tmp_out_dir (también ante error)
UI ─GET /executions/{id} (polling 2 s)─► estado real
UI ─GET /executions/{id}/artifacts/{artifact_id}─► XLSX
```

### 5.3 Retención

Tarea `purge_expired` (comando `python -m app.workers.purge`, y en modo `thread` también al arrancar y cada hora): borra binarios de uploads vencidos, borra artefactos vencidos y marca ejecuciones `expired`. Metadatos y auditoría se conservan. Detalle en ADR-0006.

## 6. Configuración (variables de entorno)

| Variable | Default dev | Notas |
|---|---|---|
| `PIANOFLOW_ENV` | `production` (fail-closed; dev lo fija explícitamente) | `development` \| `test` \| `staging` \| `production` |
| `PIANOFLOW_DEV_AUTH` | `false` | Solo válido con `PIANOFLOW_ENV=development` o `test`; en otro caso el arranque falla (ADR-0005) |
| `DATABASE_URL` | `sqlite:///./pianoflow-dev.db` | PostgreSQL en compose (ADR-0003) |
| `PIANOFLOW_JOB_BACKEND` | `thread` | `thread` \| `rq` |
| `REDIS_URL` | — | Obligatoria si `rq` |
| `PIANOFLOW_STORAGE_DIR` | `./var/storage` | Absoluta en compose; fuera de cualquier directorio servido |
| `PIANOFLOW_MAX_UPLOAD_MB` | `20` | Mapea a `Limits.max_file_bytes` |
| `PIANOFLOW_MAX_ROWS` | `200000` | Mapea a `Limits.max_rows_per_input` |
| `PIANOFLOW_UPLOAD_TTL_HOURS` | `24` | Retención de insumos (PENDIENTE validación Seguridad) |
| `PIANOFLOW_ARTIFACT_TTL_DAYS` | `7` | Retención de salidas (PENDIENTE validación Seguridad) |
| `PIANOFLOW_JOB_TIMEOUT_S` | `600` | Timeout por ejecución |
| `PIANOFLOW_MAX_ACTIVE_EXECUTIONS_PER_USER` | `3` | `queued` + `running` |
| `PIANOFLOW_MAX_ACTIVE_UPLOADS_PER_USER` | `20` | Cargas vigentes; excedido → `429 TOO_MANY_ACTIVE_UPLOADS` |
| `PIANOFLOW_MAX_EXECUTION_MB` | `100` | Suma de tamaños de los archivos de una ejecución; excedido → `413 FILE_TOO_LARGE` (`EXECUTION_TOO_LARGE`) |
| `PIANOFLOW_PURGE_INTERVAL_S` | `3600` | Intervalo de la purga en modo `thread` |
| `PIANOFLOW_THREAD_WORKERS` | `2` | Solo backend `thread` |
| `PIANOFLOW_RECIPES_DIR` | `../recipes/examples` | Seed al arrancar (ADR-0008) |

## 7. Aislamiento y autorización

- Toda receta pertenece a **un sector**. Un usuario tiene **un sector y un rol** en la POC (`operator`, `admin`, `auditor`).
- Las consultas filtran en SQL por sector/owner; un recurso no visible responde **404** (no 403) para no revelar existencia.
- Matriz (POC):

| Acción | operator | admin | auditor |
|---|---|---|---|
| Ver recetas publicadas de su sector | sí | sí | sí |
| Cargar archivos / ejecutar receta de su sector | sí | sí | no |
| Ver ejecuciones | propias | del sector | del sector (solo metadatos) |
| Descargar artefactos | propios | propios (PENDIENTE: ¿del sector?) | no |
| Administrar recetas del sector | no | sí (fuera del primer slice) | no |

- Los IDs que llegan del frontend (recipe_id, upload_id, execution_id, artifact_id) **solo identifican**; la autorización se recalcula siempre en `app.services.authorization`.

## 8. Concurrencia

- Uvicorn atiende requests; la validación de uploads corre en threadpool con un semáforo (`2` por proceso) para no bloquear el event loop ni saturar memoria.
- Ejecuciones: RQ con N procesos worker (réplicas en compose) o `ThreadPoolExecutor(PIANOFLOW_THREAD_WORKERS)`. Límite por usuario de ejecuciones activas → `429`.
- La transición `queued → running` es un `UPDATE ... WHERE status='queued'` condicional: si dos workers reciben el mismo job, solo uno ejecuta (idempotencia del lado worker).
- Una ejecución `running` cuyo `started_at + timeout + margen` venció es marcada `failed/JOB_FAILED (reason=worker_lost)` por `purge_expired` (libera el cupo del usuario). La purga corre cada `PIANOFLOW_PURGE_INTERVAL_S` (timer en modo `thread`; `python -m app.workers.purge --every 3600` en un proceso aparte) y además borra binarios huérfanos y `tmp/` viejos (gracia ≥ 1 h).

## 9. Plan incremental

| Hito | Entregable verificable | Responsable | Criterio de rollback |
|---|---|---|---|
| 0 | Esta documentación + ADR + `ux-flow.md` | arquitectura, producto-ux | n/a (solo docs) |
| 1a | `app.core`: schema, `load_recipe`, `excel/checks`, `reader`, `validate_input(s)`; fixtures sintéticos de `ventas`/`turnos` válidos e inválidos | motor-recetas | Tests rojos o import prohibido en `app.core` → no se mergea |
| 1b | Operaciones + `run_recipe` + writer; salida esperada `fixtures/synthetic/demo_prestamos/expected/` comparada en test | motor-recetas | Diferencia contra esperado sin explicación → revertir el commit del operador afectado |
| 2a | Settings, modelos, migración Alembic inicial, seed de recetas, dev auth, `GET /me`, `/recipes` | backend-api | `alembic downgrade base` limpio; migración se revierte sin pérdida (no hay datos reales) |
| 2b | `/uploads`, `/executions` con backend `thread`, artefactos, retención, auditoría; tests de IDOR, límites, idempotencia | backend-api | Feature flag por backend (`thread`); si RQ falla se sigue con `thread` en dev |
| 2c | Backend `rq` + compose (PostgreSQL, Redis, api, worker) | devops, backend-api | Volver a `PIANOFLOW_JOB_BACKEND=thread` sin cambiar código |
| 3 | Frontend pasos 1–4, historial, estados reales; Vitest + Playwright E2E con fixtures | frontend-operador | La API no cambia; revertir frontend no afecta backend |
| 4 | Receta `demo_referidos` **sin tocar `app.core`**; medición de tiempos/memoria con 200k filas | motor-recetas, qa | Si requiere cambios al motor, se documenta como ADR antes de implementarlos |

Regla general de rollback: cada hito es un conjunto de commits revertible; las migraciones tienen `downgrade` probado; los contratos solo cambian de forma aditiva dentro de v1 (campos nuevos opcionales, códigos nuevos de issue). Cambios incompatibles → `/api/v2` o `schema_version 2.0`.

## 10. Fuera del alcance de esta arquitectura

PDF/OCR, integraciones con Cichero/George/IBS/BCRA/SharePoint/Outlook, editor visual de recetas, flujo de aprobación de resultados (solo se reserva el concepto, ADR-0011), SSO real (ADR-0005), almacenamiento corporativo (adaptador futuro, ADR-0006).
