# PianoFlow — Validación de la POC

Estado: 2026-11-30. Alcance: POC con **datos sintéticos** (recetas `demo_prestamos`, `demo_referidos` y `demo_consolidado`, más recetas creadas desde el asistente de administración). Las claves, columnas y reglas son de demostración: `PENDIENTE_VALIDACIÓN_FUNCIONAL`. Este documento **no** declara el sistema listo para producción (requiere revisión de Sistemas, Seguridad, Compliance, pruebas funcionales con el sector y pruebas de carga).

## 1. Cómo ejecutar las pruebas

```bash
cd backend  && uv run ruff check . && uv run pytest -q          # motor, API, aceptación con fixtures
cd frontend && npx vitest run                                    # componentes/pantallas (jsdom)
cd frontend && npx playwright install chromium && npm run e2e    # E2E de operador y administrador (chromium, 18 tests)
python3 fixtures/synthetic/generate.py                           # regenera fixtures (determinista)
```

E2E: `frontend/playwright.config.ts` levanta solo el backend (SQLite y almacenamiento en `$TMPDIR/pianoflow-e2e`, recreado en cada corrida, `PIANOFLOW_JOB_BACKEND=thread`, auth simulada de desarrollo) y Vite con `VITE_DEV_USER=op_demo`. Usa los puertos 8000 y 5173 (deben estar libres). Cambio de usuario: el build de Vite fija `VITE_DEV_USER=op_demo`; para actuar como otro usuario dev (`admin_demo`, `admin_otro_sector`, …) los tests reescriben el header `X-Dev-User` con `page.route` (`asUser` en `e2e/helpers.ts`), lo más simple (un solo servidor Vite). Llamadas directas a la API con otra identidad: `apiCall`. Los `.xlsx` descargados se leen en Node con `unzip -p` (disponible en Linux; sin dependencias nuevas). Solo en el entorno E2E se sube `PIANOFLOW_MAX_ACTIVE_UPLOADS_PER_USER` a 200 (los flujos abandonados a propósito acumulan cargas sin usar; el límite se prueba en backend). Hay `actionTimeout` de 15 s y captura de pantalla al fallar en `frontend/test-results/`. Nota de entorno: el equipo de la corrida tiene Node 18.19; se fijó `@playwright/test@~1.49` (última línea que soporta Node 18). Con Node >= 20 puede actualizarse.

## 2. Matriz de criterios de aceptación (CLAUDE.md §3)

| # | Criterio | Evidencia | Estado |
|---|---|---|---|
| 1 | Un operador completa una ejecución de punta a punta sin ayuda técnica ni editar Excel | `frontend/e2e/operator.e2e.ts` (a) camino feliz, (f) solo teclado, (d) doble clic, (c)/(c2) recuperación. Prueba con personas reales: guion en §3 | **Parcial**: flujo automatizado verificado; falta prueba de usabilidad con operadores reales |
| 2 | Resultados equivalentes al reporte manual aprobado; tolerancias documentadas | `backend/tests/acceptance/test_run_cases.py` contra `fixtures/synthetic/demo_prestamos/expected_report.json` (esperado calculado a mano, decimales exactos, ADR-0009) | **Parcial**: cumple contra esperado sintético; **pendiente** contra reporte manual real aprobado por el sector |
| 3 | Inconsistencias detectadas y explicadas; nada se silencia ni se elimina implícitamente | `test_validate_cases.py` (claves nulas, duplicadas, columna faltante/renombrada, encabezado desplazado, hoja incorrecta, macros, corrupto, valores inválidos); `test_run_cases.py`; `backend/tests/core/test_core_join.py`; E2E (a) «sin coincidencia no significa que esté bien» y (b1)/(b2) | **Cumple** para los casos sintéticos; casos reales por relevar |
| 4 | Dos recetas distintas con las mismas operaciones, sin tocar el motor | (a) Seeds: `recipes/examples/demo_prestamos.json`, `demo_referidos.json` y `demo_consolidado.json` (varios archivos apilados + 2 cruces encadenados); `test_run_cases.py` y `test_catalog_parity.py`; `test_core_architecture.py` (motor sin dependencias web). (b) **Recetas creadas por un administrador desde el asistente, sin tocar código**: `frontend/e2e/admin.e2e.ts` (3)/(3b) arma con la UI una receta de 3 fuentes (una con varios archivos), 2 cruces encadenados y un resumen, la prueba con fixtures, la publica, y un operador la ejecuta y obtiene las mismas cifras que `expected_consolidado.json` (12/3 y 13/2 emparejadas/sin coincidencia, total 8.288,45, 15 operaciones); (6) crea otra con la operación «Apilar» y verifica el reporte (10 filas, orden y origen) | **Cumple** (demo); las recetas son ficticias y la validación funcional del sector sigue `pending` |
| 5 | Aislamiento de usuarios/sectores, versiones y auditabilidad por ejecución | `backend/tests/api/test_api_flow.py`: `test_idor_across_sectors`, `test_same_sector_roles`, `test_idempotency`, `test_seed_idempotent_and_immutable`, `test_new_version_retires_previous` (`test_api_infra.py`); hashes y eventos de ejecución en modelo (ADR-0003/0010) | **Parcial**: autorización y versionado probados; **pendiente** revisar cobertura de eventos de auditoría (no hay test dedicado a `execution_events`) y SSO real |
| 6 | Una ejecución pesada no bloquea la interfaz | Ejecución en segundo plano (ADR-0004): `test_rq_backend_with_fakeredis`, `test_active_limit_and_queue_unavailable`; E2E (d) crea la ejecución y la UI consulta estado | **Parcial**: sin prueba de carga con volumen representativo ni con worker RQ + Redis reales en E2E |
| 7 | Probado con fixtures sintéticos; no requiere Office | Todo el set usa `fixtures/synthetic/` (documentos ficticios `99xxxxxxx`, fuera del rango de DNI reales); lectura/escritura con openpyxl, sin Office | **Cumple** |

### Fuera de esta matriz (pendiente)
- Rendimiento: no medido en esta pasada (falta dataset sintético grande y reporte de máquina/tamaño/tiempo).
- Navegadores distintos de Chromium, pantallas pequeñas y lector de pantalla real: no probados. Axe (WCAG 2 A/AA, impacto serio/crítico) se corre en catálogo, carga, revisión y resultado: sin violaciones; no reemplaza una revisión manual.
- Estados `expirado` y error de red en E2E: cubiertos solo por pruebas de componentes (vitest).

## 3. Guion de prueba de usabilidad (PENDIENTE DE EJECUTAR con personas reales)

Objetivo: verificar que un operador **sin formación técnica** completa el proceso sin instrucciones verbales. Datos: solo fixtures sintéticos. Entorno: demo con usuario ficticio.

**Participantes:** 5 operadores del sector Préstamos u otro sector (sin haber visto la app). **Facilitador:** observa en silencio y no ayuda salvo bloqueo > 2 min (se registra como «ayuda requerida»). **Duración:** 20 min por persona. Consentimiento verbal; no se graba audio/pantalla sin autorización.

Consigna inicial (la única): «Necesitás generar el reporte de estadísticas de préstamos con los archivos de esta carpeta. Hacelo como lo harías normalmente.»

| Tarea | Resultado esperado | Métrica |
|---|---|---|
| T1 Encontrar e iniciar el proceso | Hace clic en «Iniciar» | Tiempo; dudas |
| T2 Cargar «Ventas» y «Turnos» (carpeta con `ventas_ok`, `turnos_ok`) | Ambas cargadas y correctas | Éxito sí/no; tiempo; errores |
| T3 Cargar un archivo equivocado (`archivo_no_xlsx` o `ventas_falta_columna`) y recuperarse | Entiende qué falló y lo reemplaza sin perder el otro | Éxito; ¿leyó el mensaje?; ¿pidió ayuda? |
| T4 Revisar y procesar | Presiona «Procesar archivos» una vez | Dudas; doble clic |
| T5 Interpretar el resultado | Explica con sus palabras si el reporte está «listo» o requiere revisión, y qué significan «sin coincidencia» | Interpretación correcta (sí/no) |
| T6 Descargar reporte e inconsistencias | Distingue ambos archivos | Éxito; confusión de nombres |
| T7 Encontrar la ejecución en el Historial | Llega a la ejecución anterior | Éxito; tiempo |

**Preguntas finales:** ¿Qué fue lo más confuso? ¿Hubo algún texto que no entendiste? ¿Confiarías en este resultado sin revisarlo? ¿Qué te faltó?

**Registro por participante:** éxito por tarea, tiempo, errores, ayudas solicitadas, puntos de confusión (cita textual sin datos personales), severidad (bloqueante / molesta / cosmética).

**Criterio de aprobación propuesto (a validar con el área):** >= 4/5 completan T1–T6 sin ayuda; 100% interpreta correctamente T5 («terminado con observaciones» ≠ «correcto»); ningún bloqueante abierto. Los hallazgos se registran en un ADR/issue y se reejecuta tras corregir.

Estado: **no ejecutado**. No se afirma resultado alguno de usabilidad.

## 4. E2E de administración y varios archivos (2026-11-30)

Comando: `cd frontend && npm run e2e` (22 tests, ~1,5 min, Chromium, Linux). Resultado de la corrida más reciente (con §5): **22 pasaron** (`(4b)` es ahora regresión de H1). Archivos: `e2e/multi.e2e.ts` (operador con `demo_consolidado`: orden subir/bajar, cifras y xlsx, archivo de otra estructura, más de 10 archivos), `e2e/admin.e2e.ts` (asistente, publicación, edición tras probar, seguridad entre sectores, Apilar, axe), `e2e/wizard.ts` y `e2e/helpers.ts`.

Cobertura de lo pedido: reordenar y verificar orden de archivos y `archivo_origen`; reporte y totales leídos del xlsx; archivo de otra estructura bloquea solo su fuente y se desbloquea al quitarlo; 11 archivos (UI y API 422 `TOO_MANY_FILES`); asistente completo con Siguiente bloqueado hasta contestar las 4 preguntas del cruce; Publicar deshabilitado con motivo hasta probar; editar tras probar vuelve a bloquear la publicación (y el backend responde 409); operador sin «Administración» (UI y 403); `admin_otro_sector` y `op_otro_sector` reciben 404 sobre recursos de otro sector; Apilar con estructuras distintas; axe WCAG A/AA sin violaciones serias/críticas en listado y los 5 pasos del asistente (y sin violaciones menores).

### Hallazgos H1 a H5: corregidos (frontend y motor), con E2E de regresión
- **H1** (borrador desde receta semilla sin `header` mostraba errores falsos): corregido. Regresión: `admin.e2e.ts (4b)`.
- **H2** (zona de prueba conservaba archivos de la definición anterior tras editar): corregido. El test `(4)` registra la anotación `archivos-viejos-en-zona-de-prueba-tras-editar` y recorre ambos caminos.
- **H3** (Detalle sin número de archivo): corregido. `multi.e2e.ts (1)` verifica que los «sin coincidencia» con la misma fila 4 se distinguen por archivo (1 y 3 según el orden de carga).
- **H4** (códigos e ids internos, «Motivo» vacío): corregido. Las hojas Observaciones/Detalle usan etiquetas de paso, «Motivo» con texto y el código al final; `(1)` lo verifica y busca columnas por encabezado.
- **H5** (Apilar con estructuras distintas no bloqueaba el paso 3 y mostraba nombres de campo del JSON): corregido. `admin.e2e.ts (6)` verifica «Siguiente» bloqueado con motivo que nombra la columna «nota», paso 3 con error, mensaje sin texto técnico, y luego el flujo corregido hasta el reporte apilado.
Resultado de la corrida final: ver el comando de §4 (18 tests).

## 5. E2E de claves por par de columnas y limpieza de valores (ADR-0016, 2026-11-30)

Archivo: `frontend/e2e/claves.e2e.ts` (4 tests en serie; backend real, auth simulada, SQLite temporal). Datos: `fixtures/synthetic/demo_claves` (100% ficticios); esperados leídos de `expected_claves.json` (calculado a mano, independiente del motor). Comando: `cd frontend && npm run e2e` (22 pasaron, 1,5 min; los 18 anteriores siguen verdes).

| Escenario | Qué verifica | Resultado |
|---|---|---|
| (a) receta A | Admin crea Stock + Bajas en el asistente, cruza «CUIL (texto)» con «Nro Documento (texto)», «Limpiar solo para comparar…» con «Quitar caracteres» `- .`; la vista previa muestra «99-12345678-9» → «99123456789»; prueba y publica. Operador ejecuta: 9 procesadas, 4 emparejadas, 5 sin coincidencia, aviso «Sin coincidencia no significa que esté bien», reporte igual a los esperados (CUIL original con guiones, puntos y espacios; vacío como «Sin dato»; total 2046,50) | OK |
| (b) receta B | Admin: «Limpiar valores» antes (CUIL → «Dejar solo los números» en columna nueva `cuil_limpio`), cruce por `cuil_limpio` ↔ «Nro Documento», luego limpieza de Producto (mayúsculas + sin acentos) y de Motivo baja (primera letra en mayúscula). Operador: 3 emparejadas, 6 sin coincidencia, valores finales exactos (p. ej. «POLIZA MEDICA», «COBERTURA ÑANDU», «Cese De Cobertura») | OK |
| (c) tipos | Con «CUIL» a la izquierda el selector derecho ofrece solo columnas de texto; con «Importe» no ofrece ninguna de texto; con «Producto» no ofrece importes, fechas ni enteros | OK |
| (d) axe | WCAG A/AA sin violaciones serias o críticas en «Cruzar» (con el editor de limpiezas abierto) y en «Limpiar valores» | OK |

Hallazgos de usabilidad (no bloquean, registrados para producto/frontend):
- **U1** — CORREGIDO: «Limpiar valores» con varias columnas ofrece «Usar las mismas limpiezas para todas las columnas»; al desmarcarla cada columna tiene su propio editor (`into` por columna). Cubierto en `frontend/tests/admin-cleaning.test.tsx`.
- **U2** — CORREGIDO: en la zona de prueba (paso 5), un `INVALID_VALUES` con `null_not_allowed` muestra «Si esa columna puede venir vacía, marcá «Puede estar vacía» en el paso Fuentes» y un botón «Ir a Fuentes». Cubierto en `frontend/tests/admin-cleaning.test.tsx`.
- **U3**: en pasos de limpieza las columnas se listan como «Título (id)» («CUIL (cuil)») y en Salidas solo como título; conviene unificar. — PENDIENTE (cosmético): unificarlo exige ajustar los selectores de `frontend/e2e/wizard.ts`.
- Pendiente: endurecer el test (b) cuando el motor defina si una limpieza que deja texto vacío produce nulo (hoy se acepta nulo, «» o «Sin dato» en esa celda); y la prueba con personas reales (§3) sigue sin ejecutarse.
