# ADR-0006 — Almacenamiento de archivos, hashes y retención

- Estado: Aceptada (2026-11-30). Plazos de retención: `PENDIENTE_VALIDACIÓN` con Seguridad/Compliance.

## Decisión
- Binarios en `PIANOFLOW_STORAGE_DIR` (fuera de directorios servidos), nunca en la DB.
- Interfaz `FileStorage` (`app.storage`): `put_stream(stream, max_bytes) -> StoredFile(key, sha256, size_bytes)`, `path_for(key) -> Path`, `delete(key)`, `exists(key)`. Implementación `LocalFileStorage`; a futuro, adaptador de storage corporativo.
- Storage keys generadas por el servidor: `uploads/<uuid4>.xlsx`, `artifacts/<execution_uuid>/<kind>.<ext>`. `path_for` valida que la ruta resuelta quede dentro del directorio base. El nombre original del usuario solo se guarda saneado en la DB para mostrar.
- SHA-256 calculado en streaming al guardar; copiado a `execution_inputs` y recalculado por el motor antes de ejecutar (detección de alteración).
- Permisos: directorio `0700`, archivos `0600`, propietario el usuario del servicio.
- Escritura atómica: archivo temporal en el mismo directorio + `rename`. Salidas del motor en un directorio temporal por ejecución que se borra siempre (`finally`).
- Retención (configurable):
  - Uploads: `PIANOFLOW_UPLOAD_TTL_HOURS` (24 h) desde la carga. Uploads `invalid` por `FILE_NOT_XLSX`: binario borrado de inmediato.
  - Artefactos: `PIANOFLOW_ARTIFACT_TTL_DAYS` (7 días) desde `finished_at`; luego la ejecución pasa a `expired`.
  - Metadatos (hashes, métricas, issues agregados, auditoría): se conservan (plazo a definir por Compliance).
- Purga: `python -m app.workers.purge` (cron/compose) y, en backend `thread`, al arrancar y cada hora. Idempotente; registra `audit_events`.

## Alternativas
- Guardar binarios en PostgreSQL: prohibido por CLAUDE.md.
- Retener insumos tanto como los artefactos: más comodidad para «Ejecutar nuevamente», más exposición de datos. Se prioriza minimización.

## Consecuencias
- «Ejecutar nuevamente» después de 24 h exige volver a cargar archivos (la UI debe explicarlo).
- No hay cifrado en reposo a nivel aplicación en la POC (se delega al volumen/infraestructura) — pendiente de Seguridad.

## Rollback
Cambiar plazos por variables de entorno. El adaptador de storage se reemplaza sin cambiar el modelo de datos (las keys son opacas).
