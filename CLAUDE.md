# CLAUDE.md — PianoFlow (Banco Piano)

> **Instrucciones de proyecto para Claude Code.** Este archivo es la fuente de contexto inicial para diseñar, implementar, probar y documentar PianoFlow. Leerlo antes de introducir cambios. Si existen requisitos contradictorios, pedir/registrar una decisión técnica; no inventar reglas de negocio bancarias.

## 1. Misión

Construir **PianoFlow**, una **aplicación web interna, multiusuario e intuitiva** para automatizar tareas repetitivas de cruce, limpieza, validación, transformación y consolidación de archivos Excel utilizados en distintos sectores de Banco Piano.

El objetivo no es reemplazar los sistemas existentes ni crear una planilla de cálculo alternativa: se busca una capa de procesamiento reutilizable que permita definir **recetas versionadas** y ejecutarlas sin programar ni manipular Excel manualmente.

**Prioridad absoluta de producto:** un operador no técnico debe poder completar una ejecución válida con un flujo guiado, claro y seguro, sin comprender conceptos como JOIN, JSON, claves compuestas o cardinalidad. La complejidad queda en la configuración de recetas, a cargo de administradores.

### Contexto real de relevamientos

En relevamientos internos se identificaron, entre otros:

| Proceso | Fuentes conocidas | Necesidad | Frecuencia / volumen observado |
|---|---|---|---|
| Estadísticas diarias de ventas de préstamos | Exportaciones de Cichero (ventas) y George (turnos) | Cruzar fuentes y generar reporte para Directorio/sucursales | 3 reportes al día; ~2 h/día de trabajo manual (a validar) |
| Programa Referidos | Registro de referidos + fuente de confirmación de altas (formato por confirmar) | Cruce de ~1.200 casos/mes, detección de duplicados, revisión de excepciones | ~12 h/mes manuales (a validar) |
| Depuración mensual de stock de seguros | Stock entregado por Sistemas + fuentes de bajas/fallecimientos (por confirmar) | Identificar registros que deban revisarse/excluirse antes de Cobranzas | Mensual; sin tiempo cuantificado |
| Posición Deudora | 2 PDF, Excel de CPD y cotización BCRA | Consolidar y detectar faltantes/vencimientos | Diario, ~10–15 min/día; **fuera del MVP por necesitar PDF** |
| Flujo de Fondos Proyectado | Excel heterogéneos de sectores y filiales | Normalización y consolidación | Diario; ~8 h/día reportadas, a confirmar; **fase posterior** |
| Control de Empresas y Grupos | Excel A, RPC, registro de informes | Cruces y controles normativos | Trimestral; reglas por validar con Compliance |

**MVP sugerido:** Estadísticas diarias de ventas de préstamos, **solo si** se obtienen exportaciones representativas y un reporte final validado. Las columnas reales, claves de cruce, fórmulas y filtros **no están confirmados**: no inventarlos. Para comenzar sin información sensible usar fixtures sintéticos con nombres claramente ficticios y reglas explícitas de demostración.

## 2. Perfiles y experiencia de usuario

### Operador (usuario principal)

El operador **no configura transformaciones**: selecciona un proceso autorizado, carga los archivos solicitados y descarga el resultado. Diseñar la UX primero para este perfil.

**Flujo principal (máximo 4 pasos visibles):**

1. **Elegir proceso**: pantalla inicial con tarjetas de procesos por nombre cotidiano, descripción en una frase, sector, última ejecución y botón destacado **«Iniciar»**. Mostrar solo recetas autorizadas. Buscador si hay varias.
2. **Cargar archivos**: wizard guiado con **una zona de carga por fuente**, nombre comprensible («Ventas de Cichero»), ejemplo/ayuda de qué archivo cargar, formatos admitidos, opción de reemplazar archivo, indicador de archivo cargado y validación automática. **Nunca** obligar a relacionar columnas manualmente.
3. **Revisar y ejecutar**: mostrar estado de validación (correcto / advertencias / bloqueos), número de filas y período si puede determinarse con certeza; botón **«Procesar archivos»** deshabilitado si hay errores bloqueantes. Advertencias con explicación clara y acción concreta.
4. **Resultados**: resumen simple y verificable (procesados, emparejados, no encontrados, duplicados/observados), estado de ejecución, descarga del **Excel final** y de **inconsistencias**. Permitir ejecutar de nuevo y consultar histórico.

**Requisitos UX no negociables:**

- Interfaz en **español (Argentina)**; lenguaje de negocio y verbos concretos. No mostrar «left join», «DataFrame» o trazas técnicas al operador.
- Diseño sobrio, profesional, legible, responsivo y accesible; priorizar desktop corporativo pero funcionar en pantallas pequeñas. Navegación consistente y baja carga cognitiva.
- Jerarquía visual clara: **una acción primaria por pantalla**. Pasos numerados, barra de progreso del flujo y estados de carga/procesamiento visibles.
- Manejar estados: vacío, cargando, validando, listo, procesando, terminado, terminado con observaciones, error y expirado.
- Los errores deben indicar **qué archivo/campo falló, por qué y qué hacer**, sin exponer detalles internos. Mensaje técnico disponible solo para soporte autorizado.
- El resultado **no debe declararse «correcto»** únicamente porque el job terminó; distinguir validaciones aprobadas, advertencias y errores. No permitir que el usuario confunda «sin coincidencia» con «sin problema».
- Permitir reintentos seguros y evitar envíos duplicados por doble clic. No perder archivos cargados por errores de formulario recuperables.
- Descargas nombradas claramente con proceso, período cuando está disponible y fecha de ejecución.
- Confirmar antes de acciones destructivas o irreversibles. Nunca sobrescribir silenciosamente resultados anteriores.
- Estados, colores e iconos siempre acompañados de **texto**; accesibilidad con teclado, focus visible, etiquetas, contraste suficiente, feedback accesible.
- Mensajes y pantallas deben funcionar con datos ficticios en demos; no mostrar nombres, DNI/CUIL reales, importes sensibles o información personal en logs ni notificaciones.
- Incluir ayuda contextual breve («¿Qué archivo tengo que subir?») y **ejemplos de formato** aprobados, no manuales extensos.

### Administrador / Analista funcional

- Puede crear, revisar, probar y publicar recetas versionadas **sin afectar las versiones ya utilizadas**.
- Define fuentes, hojas/encabezados, mapeo de columnas, claves de relación, cardinalidades, transformaciones, verificaciones y salidas.
- Inicialmente las recetas podrán configurarse mediante JSON validado por esquema y herramientas internas simples; **un editor visual drag-and-drop no es requisito del MVP**.
- Una receta nueva o modificada debe probarse con fixtures y aprobarse antes de publicarse.

### Soporte / Auditor (si se habilita)

- Consulta ejecuciones y metadatos según permisos, rastrea errores y versiones sin acceder automáticamente a datos sensibles.

## 3. Alcance y criterios del MVP

**Incluido:**

- Web multiusuario con diseño consistente y flujo guiado.
- Catálogo de recetas autorizadas; al menos una receta de demostración y arquitectura para una segunda.
- Carga de `.xlsx` y validación de tipo/tamaño/estructura; selección de hoja y encabezado definida en la receta.
- Motor determinista con operaciones mínimas: `select`, `rename`, `normalize`, `filter`, `join`, `group_by`, `aggregate`, `deduplicate` (con política explícita), `calculate` (operadores permitidos), `validate`.
- Comparación/validación del resultado contra salidas esperadas de prueba.
- Archivos de salida `.xlsx`: reporte final, inconsistencias y resumen de ejecución.
- Ejecuciones en segundo plano con estado consultable; errores recuperables.
- Persistencia de recetas versionadas, ejecuciones, hashes de archivos y eventos de auditoría.
- Tests automáticos, documentación y despliegue reproducible en entorno de pruebas.

**Fuera del MVP:**

- Lectura de PDF, OCR, scraping de fuentes externas y procesamiento de macros.
- Integraciones productivas con Outlook, SharePoint, Cichero, George, IBS o BCRA.
- Automatización de decisiones bancarias, aprobaciones operativas o escritura en sistemas core.
- Editor visual avanzado de recetas, generación de reglas por LLM, IA para determinar resultados.
- Envío automático de reportes a destinatarios sin validación y autorización.

**Criterios de aceptación iniciales:**

1. Un operador puede completar una ejecución de principio a fin sin ayuda técnica y sin editar un Excel manualmente.
2. La receta produce resultados equivalentes al reporte manual aprobado en casos de prueba; tolerancias numéricas documentadas cuando correspondan.
3. Las inconsistencias (ausentes, duplicados, problemas de tipos, cardinalidad inesperada) se detectan y explican; no se silencian ni eliminan registros implícitamente.
4. Las mismas operaciones permiten definir **dos recetas** con configuraciones diferentes sin modificar código del motor.
5. Hay aislamiento de usuarios/sectores, registro de versiones y auditabilidad de cada ejecución.
6. Una ejecución pesada no bloquea las solicitudes de la interfaz.
7. El sistema está probado con fixtures sintéticos y no requiere Office instalado en el servidor.

## 4. Arquitectura de referencia

**Enfoque:** monolito modular con API + worker de procesamiento separado. Evitar microservicios prematuros.

```text
Navegador (operador / administrador)
             |
      React + TypeScript
             | HTTPS + API
         FastAPI
       /     |      \
PostgreSQL  Cola    Almacén de archivos
(recetas,   de       (entradas/salidas, retención)
versiones,  jobs
 auditoría)  |
           Worker Python
           Motor de recetas
         Polars + openpyxl
                |
        XLSX + informe de errores
```

### Stack propuesto

| Capa | Tecnología | Por qué |
|---|---|---|
| Frontend | React + TypeScript, Vite | UI moderna y modular; buena experiencia de usuario sin instalación |
| UI | Componentes accesibles y sistema de diseño consistente (elegir librería aprobada) | Estados y formularios predecibles, accesibilidad |
| API | Python + FastAPI + Pydantic | Contratos tipados, validaciones y OpenAPI |
| Transformación | Polars | Operaciones tabulares deterministas eficientes |
| Excel | openpyxl | Lectura/escritura `.xlsx` y manejo de libros/hojas, sin ejecutar macros |
| Base de datos | PostgreSQL + SQLAlchemy + Alembic | Metadatos, transacciones, migraciones y versionado |
| Jobs | Redis + RQ (o alternativa aprobada) | Evitar bloqueo HTTP; consultar estado de tareas |
| Archivos | Directorio interno controlado en POC; adaptar a storage corporativo | Separación de DB y binarios; políticas de retención |
| Contenedores | Docker Compose para desarrollo/POC, si Sistemas lo aprueba | Entorno reproducible |
| Pruebas | pytest (backend), Vitest + Testing Library (frontend), Playwright (E2E) | Calidad funcional, regresiones y UX |

**Restricciones de diseño:**

- El motor de recetas no debe importar FastAPI, React o infraestructura web: es una librería Python testeable por sí sola.
- La UI nunca ejecuta lógica de cruces; la API no realiza trabajos pesados de manera síncrona.
- No guardar los archivos binarios dentro de PostgreSQL.
- No introducir una dependencia de IA para procesamientos deterministas.
- Las bibliotecas, versiones, licencias y despliegue requieren aprobación del Área de Sistemas antes de uso productivo.

## 5. Diseño del motor de recetas

### Contrato de entrada

Cada fuente debe definir: identificador lógico, nombre amigable, si es obligatoria, formatos, hoja esperada, fila de encabezados, columnas esperadas, tipos, normalizaciones autorizadas y reglas de validación. **Nunca asumir que la primera fila siempre es un encabezado**.

### Data mapping

Separar claramente:

1. **Esquema de fuente:** columnas/hojas tal como llegan.
2. **Esquema canónico de receta:** nombres/tipos internos establecidos.
3. **Relaciones:** claves simples/compuestas, transformaciones para comparabilidad, cardinalidad esperada (`1:1`, `1:N`, `N:1`) y política ante ausencias/duplicados.
4. **Esquema de salida:** columnas, cálculos, orden, formatos y reglas de presentación.

Los nombres parecidos de columnas **no prueban equivalencia semántica**. No inferir claves ni políticas de negocio automáticamente. El mapeo debe aprobarse con el sector.

### Motor declarativo, no código arbitrario

- Guardar cada receta como JSON validado contra un esquema **versionado**.
- Mantener un registro de operaciones permitidas (allowlist), con implementaciones específicas y tests.
- Usar resultados intermedios nombrados por etapa; no modificar implícitamente entradas originales.
- Validar receta antes de ejecutar: referencias a datasets/columnas, parámetros, tipos, operaciones autorizadas, dependencias y cardinalidad.
- Definir comportamiento explícito de valores nulos, fechas, zona horaria, separadores decimales, redondeos, conversiones monetarias y duplicados.
- Los cálculos financieros requieren precisión y política de redondeo documentada; evitar errores de coma flotante cuando corresponda.
- Prohibido `eval`, `exec`, ejecución de Python arbitrario, SQL libre del usuario, macros VBA y expresiones sin lista permitida.
- Versiones publicadas inmutables. Cada ejecución referencia **la versión exacta** y los hashes de sus entradas.

**Ejemplo meramente demostrativo — no representa reglas reales de Banco Piano:**

```json
{
  "schema_version": "1.0",
  "recipe_id": "demo_ventas",
  "version": 1,
  "display_name": "Estadísticas de préstamos (demo)",
  "inputs": [
    {"id": "ventas", "label": "Ventas (archivo de ejemplo)", "required_columns": ["operacion_id", "sucursal", "importe"]},
    {"id": "turnos", "label": "Turnos (archivo de ejemplo)", "required_columns": ["operacion_id", "canal"]}
  ],
  "steps": [
    {"id": "relacion", "op": "join", "left": "ventas", "right": "turnos", "on": ["operacion_id"], "how": "left", "cardinality": "N:1"},
    {"id": "resumen", "op": "aggregate", "input": "relacion", "group_by": ["sucursal", "canal"], "measures": [{"field": "importe", "fn": "sum", "as": "importe_total"}]}
  ],
  "outputs": [{"dataset": "resumen", "file": "estadisticas_demo.xlsx"}]
}
```

Antes de usar recetas con datos reales: acordar esquema completo, contrato de operaciones, reglas de negocio, escenarios límite y versionado.

## 6. API y modelo mínimo sugeridos

### Endpoints indicativos (no contrato final)

- `GET /api/v1/recipes` — recetas publicadas y autorizadas.
- `GET /api/v1/recipes/{id}` — detalle amigable y fuentes requeridas.
- `POST /api/v1/executions` — crea ejecución con identificador idempotente y archivos previamente subidos/asociados.
- `GET /api/v1/executions/{id}` — progreso, validaciones, resumen y estado.
- `GET /api/v1/executions/{id}/artifacts/{artifact_id}` — descarga autorizada.
- `GET /api/v1/executions` — historial accesible del usuario.
- Endpoints administrativos de recetas/versiones/publicación separados y protegidos.

### Entidades indicativas

- `users`, `sectors`, `roles`/`permissions`.
- `recipes`, `recipe_versions` (configuración JSON + aprobación/publicación).
- `executions` (versión, usuario, estado, timestamps, métricas).
- `execution_files` (tipo, hash, storage key, retención).
- `execution_events` (auditoría de cambios de estado y validaciones).

Definir índices, constraints, migraciones Alembic y ownership/permiso por sector. Nunca confiar en IDs que provengan del frontend para autorizar accesos.

## 7. Seguridad obligatoria, especialmente por tratarse de un banco

- **No usar información bancaria real en desarrollo local, repositorios, logs, screenshots ni servicios externos** sin autorización explícita. Fixtures sintéticos por defecto.
- Despliegue preferido en infraestructura interna autorizada; HTTPS obligatorio fuera de localhost.
- Autenticación corporativa (SSO/Entra ID si está disponible y aprobado) antes de producción. Para desarrollo, auth simulada **solo** bajo configuración explícita de desarrollo, imposible de activar accidentalmente en producción.
- Autorización en backend por usuario, sector, receta, ejecución y artefacto; prevenir acceso horizontal (IDOR).
- Validación de MIME/contenido real, extensiones, límite de bytes, filas y hojas; nombres de archivo seguros; controles ante archivos malformados y zip bombs.
- No ejecutar macros; aislamiento y límites de memoria/CPU/tiempo en workers; paths internos no controlados por entrada de usuario.
- Archivos temporales y salidas con control de acceso, borrado/retención configurables y eliminación de residuos tras errores.
- Secretos mediante variables de entorno/gestor corporativo; `*.env` fuera de Git; `.env.example` sin secretos.
- Logs sin PII y sin volcar filas enteras. Auditar inicio, fin, estado, versión, métricas y errores seguros.
- Cualquier integración con sistemas core, datos externos o mensajería necesita revisión de Sistemas, Seguridad y Compliance.
- Cambios que impacten pagos, cobranzas o riesgo requieren validación humana y controles adicionales. El motor **no toma decisiones bancarias autónomas**.

## 8. Diseño visual y entregables de frontend

Crear un sistema visual ligero y consistente:

- Layout: barra superior con nombre de aplicación, sector/usuario y acceso a ayuda; navegación simple (Procesos, Historial; Administración solo con permisos).
- Pantalla de inicio: título «¿Qué proceso necesitás realizar?», buscador y tarjetas con nombre claro y botón «Iniciar».
- Wizard: pasos 1–4, zona drag-and-drop **más** botón «Elegir archivo», validaciones junto al campo, resumen antes de procesar.
- Vista de progreso: indicador con estado real de backend, no porcentajes ficticios; opción de volver al historial sin cancelar.
- Pantalla de resultados: tarjeta de estado, métricas con unidades, advertencias, dos descargas diferenciadas y «Ejecutar nuevamente».
- Historial: fecha, nombre del proceso, estado, usuario autorizado, acciones disponibles; filtros simples.
- Administración: recetas en borrador/publicadas, número de versión, fecha y responsable; no exponer JSON a operadores.

**Microcopy de referencia:**

- Bueno: «Falta la columna “CUIL” en el archivo “Bajas”. Revisá que hayas elegido la exportación correcta.»
- Malo: «SchemaValidationException en input 2».
- Bueno: «Se encontraron 12 registros sin coincidencia. Descargá “Inconsistencias” para revisarlos.»
- Malo: «JOIN completed with warnings».

**Validación UX:** documentar y probar un recorrido E2E donde un operador sin formación técnica use la app sin instrucciones verbales; medir éxito, errores y puntos de confusión. No sacrificar accesibilidad por estética.

## 9. Organización de repositorio sugerida

```text
pianoflow/
├── CLAUDE.md
├── README.md
├── .env.example
├── compose.yaml
├── backend/
│   ├── pyproject.toml
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   ├── auth/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── storage/
│   │   ├── workers/
│   │   └── core/
│   │       ├── recipes/      # esquema, validadores, executor, registry
│   │       ├── operations/   # operaciones puras y testeables
│   │       └── excel/        # reader, writer, checks
│   ├── migrations/
│   └── tests/
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── features/
│   │   │   ├── recipes/
│   │   │   ├── executions/
│   │   │   └── admin/
│   │   ├── pages/
│   │   ├── api/
│   │   └── styles/
│   └── tests/
├── recipes/
│   └── examples/            # solo datos/configuraciones ficticias
├── fixtures/
│   └── synthetic/
└── docs/
    ├── architecture.md
    ├── recipe-spec.md
    ├── ux-flow.md
    ├── decisions/
    └── poc-validation.md
```

## 10. Plan de trabajo para Claude Code

Implementar incrementalmente, por verticales pequeñas que sean ejecutables y testeables. Mantener el repositorio funcionando tras cada hito.

**Fase 0 — Descubrimiento y diseño:**
- Revisar repositorio y dependencias existentes antes de crear estructura nueva.
- Especificar journey de operador, wireframes textuales, endpoints, esquema de receta y criterios de aceptación.
- Registrar supuestos y decisiones en `docs/decisions/`.
- Preparar fixtures sintéticos de dos fuentes + Excel final esperado.

**Fase 1 — Motor puro:**
- Lectores, esquema y validador de recetas, registry de operaciones, join con validación de cardinalidad, normalizaciones, reporte de inconsistencias, exportación.
- Pruebas unitarias y de integración contra fixtures; prohibido ignorar registros sin que exista una política documentada.

**Fase 2 — API y persistencia:**
- FastAPI, PostgreSQL, migraciones, endpoints de catálogo/ejecuciones/archivos, control de acceso, auditoría y worker asíncrono.
- Tests de autorización, validación de uploads, idempotencia y errores.

**Fase 3 — UX operador completa:**
- Implementar las pantallas siguiendo el flujo 1–4, con accesibilidad y estados reales.
- Probar con Playwright: camino feliz, archivo incorrecto, datos faltantes, errores, reintento y descarga.

**Fase 4 — Reutilización y validación POC:**
- Incorporar segunda receta sintética sin tocar el motor; medir tiempo/filas/memoria, verificar outputs con el área cuando haya autorización.
- Documentar resultados, límites, riesgos y cuestiones para Sistemas.

### Forma de trabajar obligatoria

1. **Antes de codificar:** inspeccionar el proyecto; proponer un plan corto y explicitar supuestos, archivos y criterios de prueba.
2. **Durante la implementación:** cambios pequeños y cohesivos; nombres claros; tipado donde aporta; comentarios solo para explicar decisiones no evidentes.
3. **No inventar requisitos bancarios:** cuando falten claves, reglas, layouts o cifras reales, usar fixtures sintéticos y marcar `PENDIENTE_VALIDACIÓN_FUNCIONAL`.
4. **Tras cada cambio:** correr linters y tests relevantes; corregir fallas; documentar comandos ejecutados y cualquier limitación.
5. **No hacer cambios disruptivos sin necesidad:** preservar datos, migraciones, interfaces y trabajo previo; no introducir grandes frameworks extra sin justificación.
6. **No afirmar que algo está listo para producción:** sin revisión de Sistemas, Seguridad, Compliance, pruebas funcionales y carga.
7. **No usar IA para decidir matches o cálculos** de forma silenciosa; cualquier futura sugerencia debe ser revisada y explicable.
8. **Optimizar primero para comprensión del operador**, luego para sofisticación técnica. No agregar pantallas o controles innecesarios.

## 11. Definition of Done por funcionalidad

Una funcionalidad está terminada cuando:

- Tiene requerimiento verificable y comportamiento documentado.
- Funciona de extremo a extremo con archivos sintéticos.
- Tiene tests relevantes (incluyendo fallos y casos límite).
- Maneja mensajes en español claros para operadores.
- Respeta autorización, privacidad y retención.
- No introduce regresiones de accesibilidad ni en el flujo principal.
- Actualiza documentación cuando cambian contratos o decisiones.
- Puede demostrarse sin credenciales ni datos reales del banco.

## 12. Primer pedido concreto a Claude Code

> Analizá este `CLAUDE.md` y el contenido actual del repositorio. Diseñá la POC de PianoFlow priorizando una UX sobresaliente para operadores no técnicos. Primero entregá el plan de implementación, el mapa de pantallas, el contrato mínimo de recetas y los supuestos abiertos del piloto Estadísticas de Préstamos. Después construí incrementalmente una versión end-to-end con **datos sintéticos**: catálogo → carga → validación → procesamiento → resultados y descargas. Mantené el motor desacoplado de la web, agregá tests y explicá cómo ejecutar todo en Linux. No inventes claves ni reglas bancarias y no utilices datos sensibles.

---

**Nota:** Este archivo describe una propuesta de POC. Toda integración productiva, decisión normativa, uso de datos reales y elección final de infraestructura deberá ser aprobada por las áreas competentes de Banco Piano.
