# ADR-0004 — Ejecuciones en segundo plano: RQ + Redis, con backend `thread` para dev/tests

- Estado: Aceptada (2026-11-30)

## Contexto
CLAUDE.md: la API no realiza trabajos pesados de forma síncrona; una ejecución pesada no debe bloquear la UI.

## Decisión
- Interfaz `JobQueue` en `app.workers.queue` con `enqueue(execution_id: UUID) -> str (job_id)`.
- `PIANOFLOW_JOB_BACKEND=rq`: Redis + RQ (compose). `job_timeout = PIANOFLOW_JOB_TIMEOUT_S`, sin reintentos automáticos de RQ.
- `PIANOFLOW_JOB_BACKEND=thread` (default dev/tests): `ThreadPoolExecutor(PIANOFLOW_THREAD_WORKERS)` en el proceso API. Misma tarea `run_execution`. Solo para desarrollo/tests; el arranque falla si `PIANOFLOW_ENV=production` y backend `thread`.
- La API **siempre** responde `202` y nunca llama a `run_recipe` en el request.
- Encolado después del commit de la fila `queued`. Si falla el encolado → ejecución `failed` con `JOB_FAILED (reason=queue_unavailable)` y `503`.
- Idempotencia del worker: `UPDATE executions SET status='running' WHERE id=? AND status='queued'`; si no afecta filas, la tarea termina sin hacer nada.
- Reintentos: no automáticos en la POC. El usuario reintenta creando una ejecución nueva (nueva `idempotency_key`) con los mismos uploads.
- Ejecuciones `running` colgadas (worker caído) → `failed/JOB_FAILED (reason=worker_lost)` por la tarea de retención tras `timeout + 60 s`.

## Alternativas
- Celery: más funcionalidades pero más configuración; no se necesita.
- `BackgroundTasks` de FastAPI: corre en el mismo proceso sin aislamiento ni límites; aceptable solo como lo que es el backend `thread`.
- Tabla de jobs en PostgreSQL (`SELECT ... FOR UPDATE SKIP LOCKED`): evita Redis, opción válida si Sistemas no aprueba Redis.

## Consecuencias
- Redis es una dependencia de infraestructura más (requiere aprobación).
- El backend `thread` no aísla memoria: no usar con archivos grandes en entornos compartidos.

## Rollback
Cambiar `PIANOFLOW_JOB_BACKEND` a `thread`; sin cambios de código ni de datos.
