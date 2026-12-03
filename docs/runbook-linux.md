# Runbook Linux (POC, datos sinteticos)

Solo desarrollo/POC. No es una guia de despliegue productivo (requiere revision de Sistemas/Seguridad).

## Requisitos
Python >= 3.12 con `uv`, Node 20 + npm; Docker + Compose v2 para la opcion 2.

## Opcion 1: sin Docker
    make dev        # o ./scripts/dev.sh
API en http://127.0.0.1:8000 (SQLite en `data/`, ejecuciones por hilos, auth simulada `X-Dev-User`), UI en http://localhost:5173.

## Opcion 2: Docker Compose (PostgreSQL + Redis + api + worker + web)
    for v in POSTGRES_PASSWORD PIANOFLOW_DB_MIGRATOR_PASSWORD PIANOFLOW_DB_APP_PASSWORD REDIS_PASSWORD; do
      printf '%s=%s\n' "$v" "$(openssl rand -hex 16)"; done > .env   # .env no se commitea
Los roles de DB (`pianoflow_migrator` dueño/migraciones, `pianoflow_app` solo DML) se crean con `deploy/postgres/initdb/10-roles.sh` solo al crear el volumen; si cambian las claves, `docker compose down -v` primero.
Redes: `frontnet` (web, api) y `backnet` interna (api, worker, purge, migrate, db, redis); web no alcanza db/redis. El servicio `purge` corre la retencion cada hora.
    docker compose config -q
    make up                       # docker compose up -d --build
    docker compose ps             # esperar api/worker "healthy"
UI: http://127.0.0.1:8080 (unico puerto publicado, solo loopback). DB y Redis no se exponen.
`PIANOFLOW_DEV_AUTH=true` esta fijado en compose.yaml solo para la POC; la app se niega a arrancar con ese flag fuera de development/test.

## Operacion
- Logs: `make logs` / `docker compose logs api worker`.
- Reiniciar limpio: `make down` (conserva volumenes). Borrar datos: `docker compose down -v` (DESTRUCTIVO: borra DB y archivos).
- Migraciones: se aplican con `alembic upgrade head` al iniciar `api`. Revisar manualmente cualquier migracion destructiva.
- Worker: limites 2 CPU / 1 GB; escalar con `docker compose up -d --scale worker=2`.
- Ejecucion colgada: reiniciar `worker`; la retencion la marca `failed/worker_lost` (ADR-0004). Reintentar creando una ejecucion nueva.
- Almacenamiento: volumen `storage` compartido api/worker en `/data/storage`; retencion por TTL (ADR-0006).

## Pendientes a validar con backend
- Nombre de cola RQ (se asume `default`), ubicacion de `alembic.ini`, ruta `/api/v1/health/ready`.
- Usuarios ficticios sembrados para `VITE_DEV_USER` (se asume `op_demo`).
