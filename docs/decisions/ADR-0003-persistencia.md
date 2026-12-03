# ADR-0003 — Persistencia: SQLAlchemy 2 + Alembic; PostgreSQL y SQLite

- Estado: Aceptada (2026-11-30)

## Decisión
- ORM SQLAlchemy 2.x (estilo tipado `Mapped[...]`), migraciones con Alembic en `backend/migrations/`.
- PostgreSQL en `compose.yaml` (entorno POC). SQLite permitido para desarrollo y tests vía `DATABASE_URL`.
- Portabilidad: enums como `VARCHAR + CHECK`, UUID como string en SQLite, `JSON` genérico (variante `JSONB` en PostgreSQL), índices únicos parciales (soportados por ambos). Lo exclusivo de PostgreSQL (trigger de inmutabilidad de `recipe_versions`) va en migración condicional al dialecto y se respalda con validación en servicio.
- Sesión síncrona (`Session`) en servicios; FastAPI la usa en endpoints `def` (threadpool). Evita mezclar async/sync en la POC.
- Esquema detallado en `docs/api-contract.md` §9. Binarios nunca en la DB (ADR-0006).
- Tests de servicios y API corren contra SQLite; un job de CI (devops) corre la suite contra PostgreSQL antes de cada hito.

## Alternativas
- Solo PostgreSQL también en tests: más fiel, pero exige contenedor para correr pytest localmente.
- ORM async: sin beneficio medible con la carga esperada.

## Trade-offs / riesgos
- Diferencias de dialecto (zonas horarias, JSON, concurrencia de escritura en SQLite). Mitigación: CI con PostgreSQL; SQLite no se usa con el backend `rq` multi-proceso.

## Rollback
Cada migración tiene `downgrade` probado (`alembic upgrade head && alembic downgrade base` en CI).
