# ADR-0005 — Autenticación simulada solo en desarrollo; SSO futuro

- Estado: Aceptada (2026-11-30)

## Decisión
- Dev auth activa **solo** si `PIANOFLOW_ENV ∈ {development, test}` **y** `PIANOFLOW_DEV_AUTH=true`.
- Si `PIANOFLOW_DEV_AUTH=true` con cualquier otro `PIANOFLOW_ENV` (o `PIANOFLOW_ENV` ausente) → **el proceso no arranca** (error en `app.settings`). Default de `PIANOFLOW_DEV_AUTH`: `false`. Test obligatorio.
- Mecanismo: header `X-Dev-User: <username>`. El servidor resuelve el usuario en la tabla `users` sembrada con usuarios ficticios (lista en api-contract.md §1). **Sector y rol vienen del servidor, nunca del header.**
- `GET /me` informa `dev_auth: true` y la UI muestra una franja visible «Entorno de desarrollo — usuarios ficticios».
- Toda autorización se resuelve en `app.services.authorization` a partir de `CurrentUser`; el mecanismo de identidad es reemplazable sin tocar servicios.
- SSO (Entra ID u otro aprobado) queda fuera de la POC; se integrará como otra implementación de `app.auth` mapeando `external_subject` → `users`.

## Alternativas
- Header con sector/rol libres: más flexible para pruebas pero permite escalar privilegios trivialmente; rechazado.
- Login con contraseña local: implica gestionar credenciales; innecesario para la POC.

## Riesgos
- CSRF: con header custom no aplica; al pasar a cookies de sesión (SSO) habrá que agregar protección CSRF y revisar CORS. Registrado para seguridad-compliance.

## Rollback
`PIANOFLOW_DEV_AUTH=false` desactiva el mecanismo; sin cambios de datos.
