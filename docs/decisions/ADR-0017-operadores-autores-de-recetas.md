# ADR-0017 — Los operadores también crean y publican recetas

- Estado: aceptado (pedido del usuario, 2026-12-01)
- Modifica: CLAUDE.md §2 («El operador no configura transformaciones») y ADR-0015 §2 (pruebas de borradores solo para administradores).

## Decisión
Se eligió la opción «Igual que el admin», en lugar de «borrador + aprobación» o «recetas personales». El operador recibe el permiso `recipes:admin`, igual que el administrador. Con ese permiso, dentro de **su sector**, puede:
- crear y editar borradores;
- probarlos;
- publicar y retirar versiones;
- descartar borradores.

## Implementación
- **Backend:**
  - `CurrentUser.can_author` se deriva de `PERMISSIONS`.
  - `require_admin`, las cargas y ejecuciones `mode=test` y la búsqueda de la prueba válida para publicar (`good_test`, que usa `AUTHOR_ROLES`) usan ese permiso en lugar de `role == "admin"`.
- **Sin cambios:**
  - el aislamiento por sector;
  - la inmutabilidad de lo publicado;
  - la regla de prueba obligatoria antes de publicar;
  - la auditoría.
- **Auditor:** sigue sin acceso (403).
- **Visibilidad de pruebas:** el operador ve solo sus propias ejecuciones de prueba. El admin ve las de todo el sector.
- **Frontend:**
  - La barra muestra «Recetas» a quien tenga `recipes:admin`, según `/me.permissions`. La UI solo muestra u oculta; quien autoriza es el backend.
  - Las rutas `/admin/recetas…` se mantienen.

## Riesgos (para revisar con Seguridad y Compliance)
- No hay doble control: un mismo operador puede crear, probar y publicar una receta que usa todo su sector.
- La «prueba» es técnica y no reemplaza la validación funcional del sector (`functional_validation` sigue `pending`).
- Si se necesita control, el próximo paso natural es el flujo «borrador + aprobación»: separar `recipes:author` de `recipes:publish`.
