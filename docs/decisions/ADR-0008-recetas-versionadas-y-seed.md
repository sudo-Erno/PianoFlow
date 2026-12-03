# ADR-0008 — Recetas JSON versionadas, inmutables, y seed desde `recipes/examples/`

- Estado: Aceptada (2026-11-30)

## Decisión
- Una receta es un JSON validado por `load_recipe` contra `schema_version` 1.0 (`docs/recipe-spec.md`).
- `recipe_versions` guarda `definition` (JSON completo) y `definition_sha256` (SHA-256 del JSON canónico: claves ordenadas, sin espacios, UTF-8).
- Estados de versión: `draft` → `published` → `retired`. Solo `draft` es editable. A lo sumo una `published` por receta (índice único parcial). `retired` sigue siendo referenciable por ejecuciones existentes y por auditoría.
- Cada ejecución referencia `recipe_version_id` (FK) y el worker ejecuta exactamente esa `definition`, aunque exista una versión posterior.
- Seed al arrancar API (y worker): para cada `recipes/examples/*.json` (dir `PIANOFLOW_RECIPES_DIR`):
  1. `load_recipe` — si falla, el arranque falla con mensaje claro (no se publica una receta inválida).
  2. Si no existe `(recipe_id, version)`: crea sector si es un sector `demo_*` en entorno dev/test (en otro entorno debe existir), crea receta y versión `published` con `source='seed'`; la anterior `published` pasa a `retired`.
  3. Si existe con el mismo `definition_sha256`: no hace nada (idempotente).
  4. Si existe con **distinto** hash: el arranque falla (`RECIPE_VERSION_IMMUTABLE`): para cambiar una receta publicada hay que incrementar `version`.
- Seed protegido por lock (advisory lock en PostgreSQL; en SQLite un solo proceso) para que API y worker no compitan.
- Recetas en `recipes/examples/` contienen solo configuraciones ficticias y llevan `functional_validation.status = "pending"`.

## Alternativas
- Publicar desde endpoints admin desde el inicio: más superficie para el primer slice; queda reservado (api-contract §8).
- Recetas en código Python: viola el principio declarativo.

## Consecuencias
- Cambiar una receta demo exige nuevo archivo/versión: deja rastro auditable.

## Rollback
Retirar una versión publicada = publicar la versión anterior como nueva versión (`N+1`) con el contenido previo. No se borran versiones referenciadas.
