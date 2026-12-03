# ADR-0015 — Creación de recetas, N fuentes con cruces encadenados y apilado

- Estado: aceptado (decisión del usuario, 2026-11-30)
- Decisiones del usuario:
  - Asistente guiado para administradores.
  - Ciclo borrador → prueba → publicar.
  - Hay que soportar el apilado de archivos.
- Complementa: ADR-0008 (seed e inmutabilidad), ADR-0010, ADR-0011, ADR-0013 y `docs/recipe-spec.md`.

## 1. Contrato de receta: `schema_version` sigue en "1.0" con cambios aditivos

Las recetas existentes siguen siendo válidas sin cambios.

### 1.1 Cruces encadenados (ya soportado; se explicita)
- `join.left` y `join.right` aceptan el id de cualquier dataset ya definido: una entrada o un step **anterior**. Ejemplo: `A ⋈ B → rel1`, y después `rel1 ⋈ C → rel2`.
- Límites: hasta 10 entradas y 50 steps, como hoy.
- Las referencias hacia adelante o circulares son error de receta.

### 1.2 Nueva op `union` (apilar datasets declarados)
```json
{"id": "todas_ventas", "op": "union", "inputs": ["ventas_norte", "ventas_sur"],
 "source_column": "origen"}
```
- `inputs`: lista de 2 a 10 datasets (entradas o steps anteriores).
- Todas las entradas tienen que tener **el mismo conjunto de columnas con el mismo tipo y escala**. Se compara por nombre, sin importar el orden. Si no coinciden, es error de receta con el detalle de columnas o tipos; no se completan columnas con nulos en silencio.
- `source_column` (opcional) agrega una columna `string` con el `id` del dataset de origen de cada fila. Si ese nombre ya existe, es error de receta.
- El orden de las filas es el de los datasets en `inputs` y, dentro de cada uno, el orden original. El resultado es determinista.
- No deduplica. Para eliminar duplicados se usa `deduplicate` explícitamente.
- La trazabilidad se conserva: cada fila mantiene su referencia `(input_id, archivo, fila Excel)` para `issues.xlsx`.

### 1.3 Entrada de varios archivos (`InputSpec.multiple`)
```json
{"id": "ventas", "multiple": {"max_files": 20, "source_column": "archivo_origen"}, ...}
```
- Opcional. Si falta o es `null`, la entrada acepta 1 archivo, como hoy.
- Con `multiple`, el operador sube de 1 a `max_files` archivos (tope duro 50) **con la misma estructura**: hoja, `header_row` y columnas de la entrada. Cada archivo se valida por separado, y el motor los apila en el orden de carga antes de los steps.
- `source_column` (opcional) agrega una columna `string` con el **número de archivo**: `"1"`, `"2"`, … según el orden de carga. No lleva el nombre del archivo, para que no viaje en el reporte; ese nombre queda en `execution_inputs`.
- Un archivo inválido bloquea toda la entrada y el issue indica cuál.
- API del motor: `inputs: Mapping[str, Path | Sequence[Path]]`, tanto en `validate_inputs` como en `run_recipe`. `validate_input` sigue validando un archivo por vez. `row_ref` en issues incluye `file_index` (base 1) cuando la entrada es múltiple.

### 1.4 Métricas por cruce
- `summary.match_steps: [step_id, ...]` (opcional) es la lista ordenada de joins que se informan. `match_step` sigue aceptándose y equivale a `[match_step]`.
- `RunResult.metrics.joins` es una lista de objetos con:
  - `step_id`
  - `label`: el `label` opcional del step (texto para el operador; si falta, `step_id`).
  - `left_rows`, `matched`, `unmatched_left`, `unmatched_right` y `duplicates_excluded`.
- Las métricas de primer nivel (`processed`, `matched`, `unmatched`) siguen saliendo del **primer** join de la lista, por compatibilidad.
- Todo step admite `label` opcional (≤ 60), con un nombre legible para el administrador y la pantalla de resultados.

## 2. Ciclo de vida editable (API admin)

Rol `admin` del sector. El servidor fija el sector de la receta: siempre es el del admin y nunca viene del cliente. Un recurso de otro sector responde 404.

| Método | Ruta | Efecto |
|---|---|---|
| GET | `/api/v1/admin/recipes` | Recetas del sector, con todas sus versiones (draft, published, retired), autor y fechas |
| POST | `/api/v1/admin/recipes` | `{definition}` crea la receta y su versión 1 en `draft`. `recipe_id` es único global (409 `RECIPE_ID_TAKEN`). En el cuerpo, `version` se ignora y la asigna el servidor; `sector` también lo fija el servidor |
| GET | `/api/v1/admin/recipes/{id}/versions/{v}` | Definición completa más el estado de validación |
| PUT | `/api/v1/admin/recipes/{id}/versions/{v}` | Reemplaza `definition`. **Solo en `draft`**; si no, 409 `RECIPE_VERSION_IMMUTABLE`. Usa control de concurrencia optimista con `If-Match: <definition_sha256>`; si no coincide, 409 `EDIT_CONFLICT` |
| POST | `/api/v1/admin/recipes/{id}/versions` | Crea un nuevo `draft` (v = máx + 1), copiado de una versión indicada o de la última publicada. Solo puede existir un draft por receta (409 `DRAFT_EXISTS`) |
| POST | `/api/v1/admin/recipes/validate` | `{definition}` devuelve `{valid, errors: [{path, code, message_es}]}`. No guarda nada. El asistente lo usa en vivo |
| DELETE | `/api/v1/admin/recipes/{id}/versions/{v}` | Descarta un draft con confirmación. Una versión publicada o retirada nunca se borra |
| POST | `/api/v1/admin/recipes/{id}/versions/{v}/publish` | Pasa a `published` y la publicada anterior a `retired` (atómico) |
| POST | `/api/v1/admin/recipes/{id}/versions/{v}/retire` | Retira una versión publicada sin reemplazarla |

**Requisitos para publicar** (si falla alguno: 409 `PUBLISH_REQUIREMENTS_NOT_MET` con `details` de cuál):
- La definición es válida.
- Existe al menos una **ejecución de prueba** de esa versión con el **mismo `definition_sha256`** y estado `succeeded` o `succeeded_with_warnings`.
- La ejecución de prueba la lanzó un admin del sector.

**Ejecuciones de prueba:**
- Usan los endpoints normales (`POST /uploads` y `POST /executions`) con `recipe_version` apuntando al draft y `"mode": "test"`.
- Solo un admin del sector puede subir archivos o ejecutar contra un draft. Un operador nunca ve drafts.
- Se guardan con `executions.is_test = true` y `definition_sha256` (mismo modelo y worker).
- Se excluyen del historial del operador y tienen la misma retención.
- Si el draft se edita, el hash cambia y la prueba anterior ya no habilita la publicación.

**Recetas seed** (ADR-0008): siguen cargándose desde `recipes/examples` como publicadas e inmutables. Desde la UI se pueden usar como base para un nuevo draft (POST versions), pero sus versiones publicadas no se editan.

**Auditoría** (sin PII, solo ids y hashes): `recipe.created`, `recipe.draft_updated`, `recipe.draft_discarded`, `recipe.test_executed`, `recipe.published` y `recipe.retired`.

**Códigos nuevos** (tabla API de ADR-0013): `RECIPE_ID_TAKEN`, `EDIT_CONFLICT`, `DRAFT_EXISTS` y `PUBLISH_REQUIREMENTS_NOT_MET`. Los errores de definición siguen como `RECIPE_INVALID` con `details[].path`.

**Mensajes de validación para el admin:**
- `load_recipe` devuelve `RecipeErrorDetail{path, code, message}`. Se agrega un texto en español para el admin (`message_es`), generado en el motor (`app/core/recipes/admin_messages.py`) con un mapa de códigos.
- Ejemplo: «El paso “Cruce con turnos” usa la columna “canal”, que no existe en “Ventas”».
- Nunca se muestran trazas de pydantic.

## 3. Uploads con entrada múltiple
- `POST /uploads` sigue subiendo un archivo por llamada.
- `POST /executions` acepta `uploads: {input_id: upload_id | [upload_id, ...]}`. Una lista solo es válida si la entrada tiene `multiple`, respeta el orden y no supera `max_files`.
- `execution_inputs` pasa a tener `position` (base 1), y la unicidad queda en `(execution_id, input_id, position)`.

## 4. Asistente de recetas (frontend, solo admin)
- Ruta `/admin/recetas`: listado. La navegación «Administración» solo aparece si `GET /me` da rol admin.
- Pasos del asistente:
  1. Datos generales.
  2. Fuentes (incluye «acepta varios archivos»).
  3. Combinaciones: lista ordenada de pasos «Apilar», «Cruzar», «Filtrar», «Quitar duplicados», «Resumir» y «Calcular». Cada uno elige sus entradas entre las fuentes y los resultados anteriores, y muestra un diagrama simple de flujo.
  4. Salidas.
  5. Revisar, probar y publicar.
- Lenguaje claro en lugar de jerga:
  - `how=left`: «Conservar todas las filas de X aunque no encuentren pareja».
  - `inner`: «Conservar solo las filas que coinciden».
  - `N:1`: «Cada fila de X debe encontrar como máximo una fila en Y».
  - Además, cada opción tiene una ayuda breve.
- La «Vista avanzada (JSON)» está disponible para el admin y se valida igual.
- Validación en vivo con `/admin/recipes/validate`, con errores junto al campo.
- La política de duplicados, de faltantes y de redondeo **no tiene valor por defecto**: el admin tiene que elegir. Así se cumple CLAUDE.md: no inferir políticas.

## Consecuencias
- Un admin puede introducir reglas de negocio. La responsabilidad funcional es del sector, y la prueba obligatoria mitiga errores, pero **no reemplaza** la validación funcional (`functional_validation` sigue siendo `pending` hasta que el sector la apruebe).
- Más superficie de autorización: hacen falta tests de IDOR sobre los endpoints admin y sobre los drafts.

## 5. Decisiones complementarias (coordinación, tras `docs/ux-admin-recetas.md` §13)

1. **`PUT` acepta borradores inválidos o incompletos.**
   - La respuesta incluye `validation: {valid, errors[]}` y el nuevo `definition_sha256`.
   - Para guardar, alcanza con que el cuerpo sea un objeto JSON con `recipe_id` coherente.
   - Publicar y probar exigen una definición válida.
2. **Formato de `path` en errores:** string con puntos y los índices en base 0, por ejemplo `steps.2.on.0` o `inputs.1.columns.3.type`.
   - `message_es` usa los nombres visibles: `label` del step o de la entrada y `header` de la columna.
   - Si falta un nombre visible, `message_es` usa el id.
3. **`EDIT_CONFLICT`** devuelve en `details`: el `current_definition_sha256`, el `updated_by_display` (nombre de usuario ficticio del sistema) y el `updated_at`.
   - No incluye la definición; el frontend la obtiene con GET.
4. **Políticas cerradas** (no hay modo «ignorar»):
   - `on_unmatched`: `report` | `error`.
   - `on_duplicate_key`: `report` | `error`.
   - `deduplicate.keep`: `first` | `none`.
5. **«Importar títulos desde un Excel de ejemplo»** queda **fuera de esta iteración** y se registra como mejora.
6. **«Probar»** está disponible solo para borradores. Una versión publicada se ejecuta por el flujo normal del operador.
7. **Descartar un borrador es un borrado lógico** (decisión de coordinación, revisión de seguridad).
   - Nuevo estado `discarded` en `recipe_versions` (migración 0005): terminal e inmutable (trigger en PostgreSQL y SQLite; no vuelve a `draft` ni cambia la definición).
   - `DELETE .../versions/{v}` borra de inmediato los binarios de uploads y artefactos de sus pruebas. Las filas de versión, ejecución y carga se conservan: las ejecuciones pasan a `expired` y las cargas quedan marcadas como borradas, para que la auditoría no apunte a ids inexistentes.
   - Las versiones `discarded` no se listan ni se pueden leer (404). El número de versión no se reutiliza.
   - **El `recipe_id` no se libera nunca**, ni siquiera si la única versión fue descartada (la receta queda oculta). Es una decisión conservadora: evita reusar un identificador referenciado por la auditoría.
   - `TEST_IN_PROGRESS`: descartar, editar, publicar y crear una prueba toman `SELECT ... FOR UPDATE` sobre la versión (PostgreSQL), así que se serializan sin errores de integridad.
8. **Publicación atómica con el hash probado.** `publish` hace un `UPDATE` condicional (`status='draft'` y `definition_sha256 = hash de la prueba`); si una edición se coló entre la verificación y la publicación responde `409 PUBLISH_REQUIREMENTS_NOT_MET` (`DEFINITION_CHANGED`). `recipe.published` registra el `test_execution_id`.
9. **Límites de abuso.** Cuerpos de `/api/v1/admin/*` (POST/PUT): máx. 512 KB y 32 niveles de anidado, controlados en el middleware antes de parsear (`413`/`422 RECIPE_INVALID`). Suma de tamaños por ejecución: `PIANOFLOW_MAX_EXECUTION_MB` (default 100; `413 FILE_TOO_LARGE`). Al validar, probar o publicar, `multiple.max_files` no puede superar `PIANOFLOW_MAX_ACTIVE_UPLOADS_PER_USER` (`RECIPE_INVALID`, `inputs.N.multiple.max_files`).
10. `RECIPE_ID_TAKEN` es global: revela que un id existe en otro sector. Enumeración aceptada para la POC.
