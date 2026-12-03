# ADR-0001 — Monolito modular y layout de repositorio

- Estado: Aceptada (decisión de coordinación, 2026-11-30)
- Alcance: POC con datos sintéticos

## Contexto
PianoFlow es una herramienta interna con pocos usuarios concurrentes y un solo equipo. CLAUDE.md §4 pide evitar microservicios y §9 sugiere un layout.

## Decisión
- Un repositorio con el layout de CLAUDE.md §9 (`backend/`, `frontend/`, `recipes/examples/`, `fixtures/synthetic/`, `docs/`).
- Backend: Python 3.12, gestionado con **uv** (`backend/pyproject.toml`, `backend/uv.lock`, venv en `backend/.venv`). Un único paquete importable `app`.
- Dos procesos desde el mismo código: API (`uvicorn app.main:app`) y worker (`rq worker` o thread pool embebido, ADR-0004).
- Límites entre módulos definidos en `docs/architecture.md` §3 y verificados por test de imports.
- `docs/decisions/` es la ubicación de los ADR (en lugar de `docs/adr/`), por coherencia con CLAUDE.md §9.

## Alternativas
- Microservicios (motor como servicio aparte): más despliegue y contratos de red sin necesidad demostrada.
- Paquetes separados (`pianoflow-engine` + `pianoflow-api`): mejor aislamiento formal pero más fricción de empaquetado; el test de imports da el mismo control a menor costo.
- Poetry/pip-tools: uv es más rápido y produce lockfile reproducible. Requiere aprobación de Sistemas para uso productivo.

## Consecuencias
- Despliegue simple; el worker escala por réplicas.
- Si el motor necesitara extraerse, `app.core` ya no depende de nada web.

## Rollback
Cambiar de gestor (uv → pip + requirements) solo afecta tooling; el código no cambia.
