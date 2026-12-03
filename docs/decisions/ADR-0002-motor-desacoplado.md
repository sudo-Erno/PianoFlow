# ADR-0002 — Motor de recetas desacoplado (`app.core`) y su API pública

- Estado: Aceptada (2026-11-30)

## Contexto
CLAUDE.md §4 exige que el motor sea una librería testeable por sí sola. motor-recetas y backend-api trabajarán en paralelo y necesitan un contrato preciso.

## Decisión
- El motor vive en `backend/app/core/` (`recipes/`, `operations/`, `excel/`, `issues.py`, `types.py`).
- Dependencias permitidas: stdlib, `polars`, `openpyxl`, `pydantic`, `defusedxml`. Prohibido importar `fastapi`, `starlette`, `sqlalchemy`, `redis`, `rq` o cualquier `app.*` fuera de `app.core`. Un test lo verifica.
- API pública (exportada en `app/core/__init__.py`), definida con tipos exactos en `docs/architecture.md` §4:
  - `load_recipe(data) -> Recipe` (lanza `RecipeDefinitionError`)
  - `validate_input(recipe, input_id, path, *, limits=None) -> InputFileReport`
  - `validate_inputs(recipe, inputs, *, limits=None) -> InputValidationReport`
  - `run_recipe(recipe, inputs, out_dir, *, limits=None, context=None) -> RunResult`
- Los problemas de datos nunca son excepciones: son `Issue` con códigos estables y determinan el `RunStatus`.
- El motor recibe **paths** ya resueltos por el servidor; nunca conoce storage keys, usuarios ni DB.
- Se agregó `validate_input` (singular) respecto del pedido inicial porque la carga valida un archivo por vez.

## Alternativas
- Motor que lee de la DB/storage directamente: acopla y dificulta tests.
- Pasar `bytes` en lugar de paths: duplica memoria con archivos de 20 MB.

## Consecuencias
- backend-api puede usar un fake con las mismas firmas; un test de contrato corre contra fake y real.
- Cambios a las firmas son cambios de contrato: actualizar architecture.md y avisar.

## Rollback
No aplica (decisión estructural); los cambios de firma se versionan con este ADR.
