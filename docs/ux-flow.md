# PianoFlow — Flujo de UX del operador

Estado: borrador v0.1 (POC). Idioma de interfaz: español (Argentina), voseo.
Proceso piloto: receta DEMO «Estadísticas de préstamos (demo)» con dos fuentes ficticias: «Ventas (archivo de ejemplo)» y «Turnos (archivo de ejemplo)».

> Todo lo que dependa de columnas, claves, reglas o períodos reales de Cichero/George está marcado `PENDIENTE_VALIDACIÓN_FUNCIONAL`. Este documento no define reglas financieras.

## 1. Principios

1. Una acción primaria por pantalla.
2. El operador nunca ve JSON, SQL, JOIN, cardinalidad, clases ni trazas. Nunca relaciona columnas.
3. «Terminado» no es «correcto»: el estado final surge de validaciones, advertencias y excepciones, no de que el job haya concluido.
4. «Sin coincidencia» no es «sin problema»: es un registro que requiere revisión.
5. Todo error indica archivo, hoja, columna (y fila si aplica), por qué y qué hacer.
6. El progreso de carga se conserva ante errores subsanables.
7. Todo estado se comunica con texto; color e icono son refuerzo.

## 2. Journey del operador

```
[1 Elegir proceso] -> [2 Cargar archivos] -> [3 Revisar y procesar] -> [4 Resultados]
                                                    |
                                          (pantalla de procesamiento)
Navegación global: Procesos | Historial
```

| Paso | Objetivo del operador | Acción primaria | Salida / condición para avanzar |
|---|---|---|---|
| 1. Elegir proceso | Encontrar su proceso cotidiano | «Iniciar» | Proceso autorizado elegido |
| 2. Cargar archivos | Subir un archivo por fuente | «Continuar» (habilitado con todas las fuentes obligatorias cargadas y sin bloqueos) | Archivos recibidos y validados automáticamente |
| 3. Revisar y procesar | Confirmar que todo está en orden | «Procesar archivos» (deshabilitado con bloqueos) | Ejecución creada (idempotente, sin doble envío) |
| (Procesamiento) | Saber que está en curso | «Volver al historial» (no cancela) | Estado final real del backend |
| 4. Resultados | Entender el resultado y descargar | «Descargar reporte final» | Reporte y/o inconsistencias descargados |

### Historias de usuario

- Como operador, quiero ver solo los procesos que tengo autorizados para no equivocarme de proceso.
- Como operador, quiero saber qué archivo tengo que subir en cada zona, con un ejemplo, para no depender de nadie.
- Como operador, quiero que la app valide mi archivo apenas lo subo para corregir antes de procesar.
- Como operador, quiero que si un archivo falla no se pierdan los demás que ya subí.
- Como operador, quiero cerrar o salir durante el procesamiento y encontrar la ejecución en el Historial.
- Como operador, quiero distinguir de un vistazo un reporte completo de uno con observaciones.
- Como operador, quiero descargar por separado el reporte final y las inconsistencias.
- Como operador, quiero ejecutar de nuevo sin perder ni pisar resultados anteriores.

## 3. Wireframes textuales

### 3.1 Layout global

```
+----------------------------------------------------------------------------+
| PianoFlow     Procesos   Historial        Sector: Préstamos | Usuario ▾   ? Ayuda |
+----------------------------------------------------------------------------+
| [Enlace "Saltar al contenido" (visible al enfocar)]                          |
|                                                                              |
|  (contenido de la pantalla)                                                  |
|                                                                              |
+----------------------------------------------------------------------------+
```

- «Administración» aparece solo con permisos y nunca para el rol operador.
- «Ayuda» abre un panel breve con «¿Qué archivo tengo que subir?» y contacto de soporte; no manuales extensos.
- Pantallas chicas: la navegación colapsa a un botón «Menú» accesible por teclado.

### 3.2 Paso 1 — Inicio / Elegir proceso

```
¿Qué proceso necesitás realizar?

[ Buscar proceso...                                   ]  (visible si hay varios)

+------------------------------+  +------------------------------+
| Estadísticas de préstamos    |  | (otro proceso autorizado)    |
| (demo)                       |  |                              |
| Cruza ventas con turnos y    |  | Descripción en una frase.    |
| arma el reporte de           |  | Sector: ...                  |
| estadísticas.                |  | Última ejecución: ...        |
| Sector: Préstamos            |  |           [ Iniciar ]        |
| Última ejecución: 28/11/2026 |  +------------------------------+
| 10:15 · Terminado con        |
| observaciones                |
|           [ Iniciar ]        |
+------------------------------+
```

Estados:
- Vacío (sin procesos autorizados): «No tenés procesos habilitados. Pedí acceso a tu responsable de sector.» Sin acción primaria; enlace «Contactar a soporte».
- Búsqueda sin resultados: «No encontramos procesos con “xyz”. Probá con otra palabra o borrá la búsqueda.» Botón «Borrar búsqueda».
- Cargando: esqueleto de tarjetas con texto «Cargando procesos…».
- Error de red: ver `NETWORK_ERROR`.

### 3.3 Paso 2 — Cargar archivos (wizard)

```
Estadísticas de préstamos (demo)
Paso 2 de 4
[1 Proceso ✔]──[2 Cargar archivos ●]──[3 Revisar]──[4 Resultados]

+--------------------------------------------------------------------------+
| Ventas (archivo de ejemplo)                         Obligatorio           |
| Estado: Falta cargar                                                      |
| +----------------------------------------------------+                    |
| |  Arrastrá el archivo acá                           |  [ Elegir archivo ]|
| |  Formato admitido: .xlsx · Tamaño máximo: PENDIENTE_VALIDACIÓN_FUNCIONAL|
| +----------------------------------------------------+                    |
| ¿Qué archivo tengo que subir?  (ver ejemplo)                              |
|   Hoja esperada: "Ventas" · PENDIENTE_VALIDACIÓN_FUNCIONAL                |
+--------------------------------------------------------------------------+
| Turnos (archivo de ejemplo)                         Obligatorio           |
| Estado: Cargado ✔  turnos_demo.xlsx · 1.240 filas detectadas              |
|   [ Reemplazar archivo ]  [ Quitar archivo ]                              |
+--------------------------------------------------------------------------+

[ Volver ]                                              [ Continuar ]
```

- Una zona por fuente. La zona es clickeable y enfocable (Enter/Espacio abre el selector); el botón «Elegir archivo» es la alternativa explícita.
- «Reemplazar archivo» no pide confirmación si todavía no se procesó. «Quitar archivo» confirma: «¿Quitar “turnos_demo.xlsx”? Vas a tener que volver a cargarlo.» [Quitar] [Cancelar].
- Cada archivo se valida al subirlo (tipo, tamaño, hoja, columnas). El error aparece junto a la zona y no afecta a las otras fuentes.
- «Continuar» deshabilitado hasta que todas las fuentes obligatorias estén cargadas; junto al botón, texto: «Falta cargar: Ventas (archivo de ejemplo).»
- Ayuda contextual «¿Qué archivo tengo que subir?»: panel con descripción en una frase, de qué sistema/área sale y una imagen o tabla de ejemplo ficticia aprobada. Contenido real `PENDIENTE_VALIDACIÓN_FUNCIONAL`.

Estados por zona de carga: vacío, cargando (subiendo), validando, cargado correcto, cargado con advertencias, error (bloqueante o recuperable).

```
Zona en error:
| Ventas (archivo de ejemplo)                                               |
| ✖ Error: Falta la columna “importe” en la hoja “Ventas” del archivo       |
|   “ventas_nov.xlsx”.                                                      |
|   Qué hacer: revisá que hayas elegido la exportación correcta y volvé a   |
|   cargarla.                          [ Reemplazar archivo ]               |
```

### 3.4 Paso 3 — Revisar y procesar

```
Paso 3 de 4
[1 ✔]──[2 ✔]──[3 Revisar y procesar ●]──[4]

Resumen de validación:  ✖ 1 bloqueo · ⚠ 1 advertencia · ✔ 1 archivo correcto
(el texto del resumen es el que se anuncia a lectores de pantalla)

+--------------------------------------------------------------------------+
| Ventas (archivo de ejemplo)   ventas_nov.xlsx                             |
| Estado: ✖ Bloqueo                                                         |
| Filas detectadas: 3.512 · Período: PENDIENTE_VALIDACIÓN_FUNCIONAL         |
| ✖ Falta la columna “importe” en la hoja “Ventas”.                         |
|   Qué hacer: volvé a cargar la exportación correcta. [Reemplazar archivo] |
+--------------------------------------------------------------------------+
| Turnos (archivo de ejemplo)   turnos_demo.xlsx                            |
| Estado: ⚠ Con advertencias                                                |
| Filas detectadas: 1.240 · Período: no se pudo determinar con certeza      |
| ⚠ Hay 3 filas con la columna “operacion_id” vacía (filas 14, 55, 90).     |
|   Qué hacer: podés procesar igual; esas filas van a figurar en            |
|   “Inconsistencias”.                                                      |
+--------------------------------------------------------------------------+

Se va a procesar:  Ventas 3.512 filas · Turnos 1.240 filas

[ Volver a cargar archivos ]            [ Procesar archivos ]  (deshabilitado)
Motivo: Hay 1 bloqueo para resolver antes de procesar.
```

- El período solo se muestra si puede determinarse con certeza; si no, «No se pudo determinar». Nunca se estima.
- «Procesar archivos» deshabilitado con `aria-disabled` y motivo visible en texto cercano (no solo tooltip). Las advertencias no bloquean, pero se listan.
- Al activarlo, el botón pasa a «Procesando…» y se desactiva (evita doble clic; el backend además usa clave idempotente).
- Si con advertencias: opción «Procesar de todos modos» no existe; el botón sigue siendo «Procesar archivos» y la advertencia explica la consecuencia.

### 3.5 Pantalla de procesamiento

```
Estadísticas de préstamos (demo) — Ejecución del 30/11/2026 14:32
Estado: Procesando

  ✔ Archivos recibidos
  ● Procesando archivos…        (etapa actual informada por el backend)
  ○ Preparando descargas

Esto puede tardar unos minutos. Podés salir de esta pantalla: la ejecución
sigue y la vas a encontrar en el Historial.

[ Volver al historial ]
```

- Sin porcentaje ni barra con avance inventado. Si el backend no informa avance medible: indicador indeterminado con la etapa actual. Si informa filas procesadas reales, se pueden mostrar como texto («Filas procesadas: 1.200 de 3.512») solo si el dato es real.
- Región `aria-live="polite"` anuncia cada cambio de etapa.
- «Volver al historial» no cancela. «Cancelar ejecución» (si se habilita) pide confirmación: «¿Cancelar el procesamiento? Se descartará esta ejecución y no se generarán archivos.» [Cancelar ejecución] [Seguir procesando].
- Si el procesamiento supera un tiempo esperado (`PENDIENTE_VALIDACIÓN_FUNCIONAL`), texto: «Está tardando más de lo habitual. Podés esperar o volver más tarde; no hace falta que vuelvas a cargar nada.»

### 3.6 Paso 4 — Resultados

Caso A: terminado (sin observaciones).

```
Paso 4 de 4
+--------------------------------------------------------------------------+
| ✔ Terminado — Reporte completo, sin observaciones                         |
| Todas las validaciones se aprobaron. No hay registros para revisar.       |
| Ejecutado el 30/11/2026 14:35 por …                                       |
+--------------------------------------------------------------------------+
Resumen
  Filas recibidas ........ 3.512 filas
  Filas procesadas ....... 3.512 filas
  Emparejadas ............ 3.512 filas
  Sin coincidencia ....... 0 filas
  Duplicadas ............. 0 filas
  Observadas ............. 0 filas

[ Descargar reporte final ]   [ Descargar inconsistencias ] (vacío, informa 0)
[ Ejecutar nuevamente ]   [ Ver historial ]
```

Caso B: terminado con observaciones.

```
+--------------------------------------------------------------------------+
| ⚠ Terminado con observaciones — Revisá las inconsistencias antes de usar  |
|   el reporte                                                              |
| El reporte se generó, pero 12 registros requieren revisión. Un registro   |
| sin coincidencia no significa que esté bien: hay que revisarlo.           |
+--------------------------------------------------------------------------+
Resumen
  Filas recibidas ........ 3.512 filas
  Filas procesadas ....... 3.500 filas
  Emparejadas ............ 3.488 filas
  Sin coincidencia ....... 12 filas      [Ver detalle]
  Duplicadas ............. 4 filas       [Ver detalle]
  Observadas ............. 8 filas       [Ver detalle]

Advertencias
  ⚠ Se encontraron 12 registros sin coincidencia. Descargá “Inconsistencias”
    para revisarlos.
  ⚠ …

Descargas
  1. Reporte final         [ Descargar reporte final ]
     Excel con el resultado del proceso.
  2. Inconsistencias       [ Descargar inconsistencias ]   (acción destacada)
     Excel con cada registro a revisar: archivo, hoja, fila y motivo.

[ Ejecutar nuevamente ]   [ Ver historial ]
```

- En el caso B, la acción primaria visual pasa a «Descargar inconsistencias»; el reporte final sigue disponible. Se prohíbe el verde de éxito; se usa estilo de advertencia.
- Las cifras son las que devuelve el backend; la UI no calcula ni redondea. Si el backend no puede informar una cifra, se muestra «No disponible», nunca 0.
- Relación entre filas (cuáles se suman y cómo) `PENDIENTE_VALIDACIÓN_FUNCIONAL`: los números del ejemplo son ilustrativos, no prometen cifras.

Caso C: error (ver estados). Sin descargas; acciones «Reintentar» y «Volver a cargar archivos».

### 3.7 Historial

```
Historial

Filtros: Proceso [Todos ▾]  Estado [Todos ▾]  Fecha [Últimos 30 días ▾]

| Fecha y hora      | Proceso                         | Estado                       | Usuario | Acciones                     |
|-------------------|---------------------------------|------------------------------|---------|------------------------------|
| 30/11/2026 14:32  | Estadísticas de préstamos (demo)| ● Procesando                 | Vos     | Ver estado                   |
| 28/11/2026 10:15  | Estadísticas de préstamos (demo)| ⚠ Terminado con observaciones| Vos     | Ver resultado · Descargar    |
| 27/11/2026 10:02  | Estadísticas de préstamos (demo)| ✔ Terminado                  | Vos     | Ver resultado · Descargar    |
| 12/10/2026 09:40  | Estadísticas de préstamos (demo)| ⌛ Expirado                   | Vos     | Ver detalle · Ejecutar de nuevo |
```

- Vacío: «Todavía no hiciste ninguna ejecución. Elegí un proceso para empezar.» [Ir a Procesos].
- Solo se listan ejecuciones que el usuario está autorizado a ver.
- En pantallas chicas la tabla se convierte en lista de tarjetas.
- No se permite borrar resultados desde la UI del operador en el MVP. Si se habilitara, requiere confirmación con texto explícito.

## 4. Estados

| Estado | Texto visible | Icono sugerido | Acciones disponibles |
|---|---|---|---|
| Vacío | «Todavía no cargaste este archivo.» / «No hay ejecuciones.» | Documento punteado | Elegir archivo; Iniciar un proceso |
| Cargando | «Subiendo “{archivo}”…» | Spinner / flecha arriba | Cancelar subida |
| Validando | «Revisando “{archivo}”…» | Lupa / spinner | Esperar (sin acciones destructivas) |
| Listo | «Todo en orden. Podés procesar los archivos.» (o «Listo con advertencias») | Tilde (✔) o triángulo (⚠) | Procesar archivos; Reemplazar archivo |
| Procesando | «Procesando archivos…» + etapa real | Reloj / indicador indeterminado | Volver al historial; (opcional) cancelar con confirmación |
| Terminado | «Terminado — reporte completo, sin observaciones» | Tilde (✔) | Descargar reporte final; Ejecutar nuevamente |
| Terminado con observaciones | «Terminado con observaciones — revisá las inconsistencias» | Triángulo de advertencia (⚠) | Descargar inconsistencias; Descargar reporte final; Ejecutar nuevamente |
| Error (recuperable) | «No pudimos completar la acción: {motivo}. {Qué hacer}» | Cruz (✖) | Reintentar; Reemplazar archivo; archivos cargados se conservan |
| Error (bloqueante) | «No se puede continuar: {motivo}.» | Cruz (✖) | Corregir/reemplazar archivo; Contactar a soporte |
| Expirado | «Esta ejecución venció y los archivos ya no están disponibles.» | Reloj tachado (⌛) | Ejecutar nuevamente; Ver historial |

Mapa de transiciones:

```
vacío -> cargando -> validando -> listo -> procesando -> terminado
                        |                      |   \-> terminado con observaciones
                        v                      v
                  error recuperable        error (JOB_FAILED) -> reintentar -> listo
                        |
                 (reemplazar) -> cargando
terminado / terminado con observaciones -> expirado (por retención)
```

### Diferencias críticas

| | Terminado | Terminado con observaciones |
|---|---|---|
| Condición (decidida por backend) | Validaciones aprobadas y 0 excepciones | El job terminó, pero hay advertencias o registros en inconsistencias |
| Título | «Terminado» | «Terminado con observaciones» |
| Estilo | Éxito (con texto e icono tilde) | Advertencia (con texto e icono triángulo) |
| Acción destacada | Descargar reporte final | Descargar inconsistencias |
| Mensaje obligatorio | «Sin registros para revisar.» | «Hay N registros para revisar. Sin coincidencia no significa sin problema.» |

Regla: si existe cualquier excepción crítica (ver `PENDIENTE_VALIDACIÓN_FUNCIONAL` qué es «crítica» por receta), el estado no puede ser «Terminado». El frontend no decide el estado: lo recibe del backend y lo renderiza.

## 5. Catálogo de microcopy y contrato de mensajes

### 5.1 Contrato

El backend devuelve, para cada mensaje: `code` estable, `severity` (`blocking` | `warning` | `info`), `params` (valores a interpolar) y `location` opcional. El frontend mapea `code` a texto. No se renderiza nunca texto del backend ni mensajes internos. Un código desconocido se muestra con `UNKNOWN_ERROR`.

Forma ilustrativa (no impone el modelo interno del backend):

```
{ "code": "MISSING_COLUMNS", "severity": "blocking",
  "params": { "file": "ventas_nov.xlsx", "source": "Ventas (archivo de ejemplo)",
              "sheet": "Ventas", "columns": ["importe"] },
  "location": { "file": "...", "sheet": "...", "column": "...", "row": null } }
```

Reglas de contrato:
- Los `params` nunca incluyen valores de celdas con datos personales (nombres, DNI/CUIL, importes). Se identifican filas por número, no por contenido.
- Si hay más de 5 filas/columnas afectadas, el frontend muestra las primeras 5 y «y N más» (el detalle completo está en el Excel de inconsistencias).
- Los códigos son estables: no se renombran; se agregan nuevos y se deprecan sin reutilizarlos.
- Plantilla de texto: **{archivo / hoja / columna / fila} + por qué + qué hacer**.
- Plurales: el texto tiene variantes `una`/`otras` según `count`.
- Para soporte autorizado existe `support_ref` (id de correlación) mostrado como «Código de soporte: …» en errores `JOB_FAILED` y `UNKNOWN_ERROR`; el detalle técnico no se muestra al operador.

### 5.2 Mensajes

Gravedad: B = bloqueante, A = advertencia, I = informativo, E = error de ejecución.

| Código | Sev. | Parámetros | Texto para el operador |
|---|---|---|---|
| FILE_NOT_XLSX | B | file, source | El archivo “{file}” no es un Excel .xlsx. Guardalo como «Libro de Excel (.xlsx)» o volvé a exportarlo desde el sistema y cargalo de nuevo en «{source}». |
| FILE_TOO_LARGE | B | file, max_mb | El archivo “{file}” pesa más de {max_mb} MB y no se puede cargar. Revisá que sea la exportación correcta; si lo es, avisá a soporte. |
| FILE_CORRUPT | B | file | No pudimos abrir “{file}”: parece dañado o protegido con contraseña. Volvé a exportarlo o quitale la contraseña y cargalo de nuevo. |
| FILE_HAS_MACROS | B | file | “{file}” contiene macros, que PianoFlow no admite. Guardalo como .xlsx sin macros y cargalo de nuevo. |
| SHEET_NOT_FOUND | B | file, sheet | No encontramos la hoja “{sheet}” en el archivo “{file}”. Revisá que sea la exportación correcta y que no hayas cambiado el nombre de la hoja. |
| MISSING_COLUMNS | B | file, sheet, columns | Falta la columna “{columns}” en la hoja “{sheet}” del archivo “{file}”. Revisá que hayas elegido la exportación correcta. (Varias: «Faltan las columnas “a”, “b”…») |
| HEADER_NOT_FOUND | B | file, sheet | No encontramos los encabezados esperados en la hoja “{sheet}” de “{file}”. Revisá que el archivo no tenga filas agregadas o movidas arriba de la tabla. Ubicación del encabezado: PENDIENTE_VALIDACIÓN_FUNCIONAL. |
| EMPTY_FILE | B | file, sheet | La hoja “{sheet}” de “{file}” no tiene datos para procesar. Cargá un archivo con registros. |
| WRONG_SOURCE | A/B | file, source | Parece que “{file}” no corresponde a «{source}». Revisá que no hayas intercambiado los archivos. (Gravedad según receta: PENDIENTE_VALIDACIÓN_FUNCIONAL.) |
| REQUIRED_SOURCE_MISSING | B | source | Falta cargar «{source}». Cargalo para poder continuar. |
| DUPLICATE_KEYS | A | file, sheet, column, count, rows | Hay {count} registros repetidos en “{column}” de la hoja “{sheet}” de “{file}” (filas {rows}). Quedan marcados en «Inconsistencias»; revisalos antes de usar el reporte. (Si debe bloquear o no: PENDIENTE_VALIDACIÓN_FUNCIONAL.) |
| UNMATCHED_ROWS | A | count, file, sheet | Se encontraron {count} registros de “{file}” sin coincidencia en el otro archivo. Descargá «Inconsistencias» para revisarlos. Sin coincidencia no significa que estén bien. |
| INVALID_VALUES | A/B | file, sheet, column, count, rows, expected | Hay {count} valores no válidos en la columna “{column}” de la hoja “{sheet}” de “{file}” (filas {rows}). Se esperaba {expected}. Corregí el archivo de origen y volvé a cargarlo, o procesá y revisá «Inconsistencias». |
| EMPTY_KEY_VALUES | A | file, sheet, column, count, rows | Hay {count} filas con “{column}” vacía en la hoja “{sheet}” de “{file}” (filas {rows}). Van a figurar en «Inconsistencias». |
| PERIOD_UNDETERMINED | I | source | No pudimos determinar con certeza el período de «{source}». Revisalo vos antes de usar el reporte. |
| PERIOD_MISMATCH | A | sources | Los archivos parecen ser de períodos distintos. Revisá que hayas cargado los archivos del mismo período. (Regla: PENDIENTE_VALIDACIÓN_FUNCIONAL.) |
| RESULT_WITH_OBSERVATIONS | A | count | El reporte se generó, pero {count} registros requieren revisión. Descargá «Inconsistencias» antes de usar el reporte. |
| JOB_FAILED | E | support_ref | No pudimos terminar el procesamiento. No se generó ningún archivo. Podés reintentar; tus archivos siguen cargados. Si vuelve a pasar, avisá a soporte con el código {support_ref}. |
| EXECUTION_EXPIRED | E | date | Esta ejecución venció el {date} y los archivos ya no están disponibles. Ejecutá el proceso nuevamente. |
| ARTIFACT_NOT_AVAILABLE | E | artifact | La descarga «{artifact}» no está disponible. Probá actualizar la pantalla o ejecutar de nuevo. |
| UPLOAD_FAILED | E | file | No se pudo subir “{file}” (se cortó la conexión). Volvé a intentarlo; los otros archivos no se perdieron. |
| NETWORK_ERROR | E | — | No hay conexión con PianoFlow. Revisá tu red y reintentá; no se perdió lo que ya cargaste. |
| SESSION_EXPIRED | E | — | Tu sesión venció. Volvé a ingresar; los archivos cargados se conservan por un tiempo limitado. |
| NOT_AUTHORIZED | B | — | No tenés permiso para este proceso. Pedí acceso a tu responsable de sector. |
| DUPLICATE_SUBMISSION | I | — | Esta ejecución ya se envió. La estamos mostrando para que no se procese dos veces. |
| UNKNOWN_ERROR | E | support_ref | Algo salió mal. Probá de nuevo; si sigue pasando, avisá a soporte con el código {support_ref}. |

Textos de interfaz fijos (selección):
- Botones: «Iniciar», «Elegir archivo», «Reemplazar archivo», «Quitar archivo», «Continuar», «Volver», «Procesar archivos», «Volver al historial», «Descargar reporte final», «Descargar inconsistencias», «Ejecutar nuevamente», «Ver historial».
- Ayuda: «¿Qué archivo tengo que subir?».
- Confirmaciones destructivas: siempre con el nombre del elemento y botón con verbo concreto («Quitar», «Cancelar ejecución»), nunca «Aceptar».

## 6. Accesibilidad

- **Teclado**: todo operable con Tab/Shift+Tab/Enter/Espacio; orden de foco = orden visual; zona de carga activable con Enter/Espacio; sin trampas de foco; modales devuelven el foco al disparador. Enlace «Saltar al contenido».
- **Foco visible**: contorno de al menos 2 px con contraste 3:1 contra el fondo adyacente, nunca eliminado.
- **Etiquetas**: cada zona de carga con `label` («Ventas (archivo de ejemplo)»); botones con texto, no solo icono; barra de pasos como lista ordenada con «Paso 2 de 4» y `aria-current="step"`.
- **Anuncios**: región `aria-live="polite"` para cambios de estado (cargando, validando, procesando, terminado); `role="alert"` solo para errores bloqueantes tras una acción del usuario. Al llegar a Resultados el foco va al título del estado.
- **Errores**: junto al campo, asociados con `aria-describedby`; resumen de errores al tope del paso con enlaces a cada zona.
- **Contraste**: texto 4.5:1 (3:1 texto grande y componentes de UI), incluyendo estados deshabilitados legibles con el motivo.
- **No depender del color**: todo estado = texto + icono + color (ej. «⚠ Terminado con observaciones»). Iconos decorativos con `aria-hidden`.
- **Botón deshabilitado**: usar `aria-disabled` y motivo en texto visible, para que sea enfocable y explicable.
- **Responsivo y zoom**: usable a 200% de zoom y en pantallas chicas; objetivos táctiles ≥ 44 px; sin pérdida de información al reflujo.
- **Movimiento**: respetar `prefers-reduced-motion`; sin contenido que parpadee ni límites de tiempo en pasos del wizard.
- **Tablas**: encabezados `th` con `scope`; en pantallas chicas, lista con las mismas etiquetas.

## 7. Nombres de descarga

Patrón:

```
{proceso}_{periodo?}_{AAAAMMDD-HHMM}_reporte.xlsx
{proceso}_{periodo?}_{AAAAMMDD-HHMM}_inconsistencias.xlsx
```

- `{proceso}`: slug del nombre del proceso, minúsculas, sin acentos ni espacios (guiones bajos), p. ej. `estadisticas-prestamos-demo`.
- `{periodo}`: solo si el backend lo determina con certeza (formato `AAAAMM` o `AAAAMMDD` según el proceso: PENDIENTE_VALIDACIÓN_FUNCIONAL); si no, se omite junto con su guion bajo.
- `{AAAAMMDD-HHMM}`: fecha y hora de ejecución, hora de Argentina (UTC-3).
- Ejemplos: `estadisticas-prestamos-demo_202611_20261130-1432_reporte.xlsx`, `estadisticas-prestamos-demo_20261130-1432_inconsistencias.xlsx`.
- Nunca se sobrescribe: cada ejecución genera nombres únicos por fecha-hora; ante colisión en el mismo minuto se agrega sufijo `-2`.
- El archivo «resumen de ejecución» del alcance del MVP se nombra con el sufijo `_resumen.xlsx` (decisión pendiente: si se expone al operador o solo a soporte).
- El nombre es construido por el backend; el frontend lo usa en `Content-Disposition` sin recomponerlo.

## 8. Plan de prueba de usabilidad

**Participantes**: 5 a 8 personas de áreas operativas sin formación técnica, que no participaron del diseño. Datos: fixtures sintéticos. Sin instrucciones verbales ni ayuda del moderador (salvo bloqueo total de más de 3 minutos, que se registra como fallo).

**Preparación**: 3 juegos de archivos ficticios: (a) correcto; (b) con un error subsanable (columna faltante en Ventas); (c) correcto pero con registros sin coincidencia/duplicados.

| # | Tarea | Éxito si… |
|---|---|---|
| T1 | «Ejecutá el proceso Estadísticas de préstamos (demo) con estos archivos.» (juego a) | Completa pasos 1–4 sin ayuda y descarga el reporte final |
| T2 | «Cargá estos archivos» (juego b) y resolvé lo que aparezca | Identifica el archivo y la columna que fallan, reemplaza el archivo y continúa sin recargar el otro |
| T3 | «¿Se puede procesar ahora?» ante un bloqueo | Responde que no y explica por qué con sus palabras |
| T4 | Ejecutá con el juego c y decime si el reporte está listo para usar | Distingue «Terminado con observaciones» de uno completo; descarga las inconsistencias; explica que sin coincidencia requiere revisión |
| T5 | «Encontrá la ejecución de hace un rato y descargá de nuevo el resultado» | Llega desde Historial sin ayuda |
| T6 | «Volvé a ejecutar el proceso» | Usa «Ejecutar nuevamente» y entiende que no pisa el resultado anterior |
| T7 | Durante el procesamiento: «Salí de esta pantalla y volvé a ver cómo va» | Retoma desde Historial |
| T8 | Solo teclado (al menos 1 participante) y/o lector de pantalla (si se dispone): T1 | Completa sin usar mouse |

**Métricas observables**

| Métrica | Objetivo inicial (a ajustar) |
|---|---|
| Tasa de éxito T1 sin ayuda | ≥ 80% (≥ 4 de 5) |
| Tiempo T1 | Medido; referencia ≤ 5 min tras subir archivos (PENDIENTE_VALIDACIÓN_FUNCIONAL) |
| Errores de interacción (clics en lugar equivocado, intentos fallidos) | ≤ 2 por tarea |
| Comprensión de errores (T2, T3): explica archivo, columna y acción | 100% |
| Distinción terminado vs. con observaciones (T4) | 100%; cualquier confusión es severidad alta |
| Doble envío accidental | 0 ejecuciones duplicadas |
| Pedidos de ayuda / vacilaciones > 10 s | Registrar cada punto de confusión |
| Satisfacción: SEQ (1–7) por tarea | ≥ 5 promedio |
| Teclado (T8) | Éxito sin trampas de foco |

**Registro**: por sesión, grabación de pantalla autorizada con datos ficticios, notas de puntos de confusión, citas literales. Los hallazgos se clasifican por severidad: crítica (impide completar o lleva a usar un resultado con excepciones como correcto), alta, media, baja. No se libera el piloto con hallazgos críticos abiertos.

## 9. Pendientes

- `PENDIENTE_VALIDACIÓN_FUNCIONAL`: columnas, hojas, período, tamaño máximo, claves, definición de «excepción crítica», relación entre las cifras de resultado, gravedad de `DUPLICATE_KEYS`, `INVALID_VALUES`, `WRONG_SOURCE` y `PERIOD_MISMATCH`, tiempos esperados y política de retención/expiración.
- Acordar con backend el modelo definitivo de `location` y `params` y la lista de estados (`status`, con `completed` vs. `completed_with_observations` decidido en servidor).
- Decidir si «Cancelar ejecución» entra en el MVP.
- Decidir si el resumen de ejecución se expone al operador.
- Ejemplos de archivo y textos de ayuda reales a aprobar por el sector.

## 10. Cambios por ADR-0015: varios archivos por fuente y resultados por cruce

Complementa §3.3 (carga) y §3.6 (resultados). Solo cambia lo descrito acá; el resto del flujo no se modifica. El operador sigue sin ver cruces, apilados ni columnas: ve «archivos» y «coincidencias».

### 10.1 Zona de carga de entrada múltiple (paso 2)

Se usa cuando la receta define que la fuente acepta varios archivos. Las fuentes de un solo archivo no cambian.

```
+--------------------------------------------------------------------------+
| Ventas de Cichero (demo)                      Obligatorio · hasta 20 archivos |
| Estado: 2 archivos cargados · 1 con error                                   |
| +----------------------------------------------------+                      |
| |  Arrastrá uno o más archivos acá                   |  [ Agregar archivos ]|
| |  Formato admitido: .xlsx · Máximo: 20 archivos      |                      |
| +----------------------------------------------------+                      |
| Archivos (se procesan en este orden):                                       |
|  1. ventas_norte.xlsx   ✔ Correcto · 1.240 filas     [ ▲ ][ ▼ ][ Reemplazar ][ Quitar ] |
|  2. ventas_sur.xlsx     ✖ Falta la columna “importe” en la hoja “Ventas”.   |
|                          Qué hacer: reemplazalo por la exportación correcta. |
|                                                      [ ▲ ][ ▼ ][ Reemplazar ][ Quitar ] |
|  3. ventas_este.xlsx    ✔ Correcto · 980 filas       [ ▲ ][ ▼ ][ Reemplazar ][ Quitar ] |
| Total: 2.220 filas en archivos correctos                                    |
| ✖ No se puede continuar hasta resolver “ventas_sur.xlsx”.                   |
+--------------------------------------------------------------------------+
```

- Lista numerada con el orden de carga (que es el orden de apilado). «Agregar archivos» agrega al final; también se puede arrastrar varios a la vez. Cambiar el orden con botones «Subir»/«Bajar» (`aria-label` «Subir “ventas_sur.xlsx” a la posición 1»; anuncio `aria-live` tras mover). El orden solo se muestra si importa para el proceso; no se explican apilados.
- **Validación por archivo**: cada archivo se valida al subirlo (tipo, tamaño, hoja, columnas) y su error aparece **en su fila**, con el mismo contrato de mensajes (archivo, hoja, columna, fila, por qué, qué hacer). El mensaje incluye siempre el nombre del archivo y su posición.
- **Un archivo inválido bloquea toda la fuente**: el estado de la zona es «Error: 1 archivo para corregir», «Continuar» queda deshabilitado con el motivo: «Resolvé “ventas_sur.xlsx” (archivo 2 de «Ventas de Cichero (demo)»).» Los archivos válidos y las demás fuentes **se conservan**. Para resolverlo: «Reemplazar» o «Quitar».
- «Quitar» pide confirmación con nombre: «¿Quitar “ventas_norte.xlsx”? Vas a tener que volver a cargarlo.» [Quitar] [Cancelar]. «Reemplazar» no confirma (igual que archivo único).
- **Máximo**: al llegar al tope el botón «Agregar archivos» se desactiva con motivo en texto («Ya cargaste el máximo: 20 archivos.»). Si el usuario suelta más archivos de los permitidos, se aceptan hasta el tope y se informa `TOO_MANY_FILES` («Cargaste {count} archivos en «{source}» y el máximo es {max}. Quitá {exceso} para continuar.»); los que sobran no se suben.
- Estados por archivo: subiendo, validando, correcto, correcto con advertencias, error. Estado de la zona: vacío, cargando, validando, correcto, con advertencias, error (resume cantidades).
- Una sola archivo es válido (mínimo 1). Si la fuente es obligatoria y no hay ninguno: `REQUIRED_SOURCE_MISSING`.
- Nombres de archivo son datos de pantalla del propio operador; no se incluyen en el reporte ni en los logs (ADR-0015 §1.3).
- Mensajes nuevos: `TOO_MANY_FILES` (ver arriba). Los demás códigos por archivo usan los de §5.2; el frontend recibe `file_index` en `location` y arma «archivo {n} de {total}».
- Paso 3 (revisar): la tarjeta de la fuente lista cada archivo con sus filas y el total («Ventas de Cichero (demo): 3 archivos, 2.220 filas»). Las advertencias indican el archivo.

Accesibilidad: lista como `ol` con etiquetas; cada botón con `aria-label` específico; foco permanece en el botón al reordenar; errores asociados con `aria-describedby`; sin depender solo del drag.

### 10.2 Resultados con métricas por cruce (paso 4)

La receta puede informar uno o más cruces con un nombre legible definido por el administrador. Se agrega un bloque «Detalle por cruce» entre el «Resumen» general y las «Advertencias». Las cifras de primer nivel del «Resumen» siguen siendo las del **primer** cruce informado (compatibilidad); el detalle muestra todos.

```
Resumen
  Filas recibidas ........ 3.512 filas
  Filas procesadas ....... 3.500 filas
  ...

Detalle por cruce
  Cruce con turnos
    3.500 filas revisadas · 3.488 emparejadas · 12 sin coincidencia · 4 duplicadas excluidas   [Ver detalle]
  Cruce con sucursales
    3.488 filas revisadas · 3.488 emparejadas · 0 sin coincidencia · 0 duplicadas excluidas

Advertencias
  ⚠ Cruce con turnos: 12 registros sin coincidencia. Descargá “Inconsistencias” para revisarlos.
```

- Formato de línea: «{etiqueta del cruce}: {matched} emparejadas, {unmatched} sin coincidencia[, {dup} duplicadas excluidas]». Se usa `label`; si falta, un texto genérico («Cruce 1», «Cruce 2») y nunca el id interno.
- **Sin coincidencia ≠ sin problema**: cualquier cruce con sin coincidencia > 0 o duplicadas > 0 muestra icono ⚠ + texto «Requiere revisión» en su tarjeta, el estado global pasa a «Terminado con observaciones» (lo decide el backend), la acción destacada es «Descargar inconsistencias» y se mantiene el texto fijo «Sin coincidencia no significa que esté bien». Un cruce en 0/0 muestra «✔ Sin registros para revisar en este cruce»; el global solo es «Terminado» si **todos** los cruces y validaciones están limpios.
- Las cifras las informa el backend; si falta alguna: «No disponible», nunca 0. Etiquetas con unidades («filas»).
- Un cruce no incluido en `summary.match_steps` no se muestra, pero sus excepciones siguen yendo a «Inconsistencias» y a las advertencias globales (no se oculta información).
- `[Ver detalle]` filtra los primeros registros (máx. 5 + «y N más») por número de fila, sin valores de celdas; el detalle completo está en el Excel de inconsistencias.
- Con varios archivos de una fuente, las filas observadas se ubican por «archivo {n}, hoja, fila».
- En pantallas chicas, cada cruce es una tarjeta apilada con las mismas etiquetas; para lectores de pantalla, la tarjeta es un `section` con título del cruce y lista de cifras.
- Historial: sin cambios; el estado es el global.

Pendiente (`PENDIENTE_VALIDACIÓN_FUNCIONAL`): qué cruces informar al operador y relación entre cifras de cada cruce (no se prometen sumas). Copy de `TOO_MANY_FILES` y nuevos estados a validar con usabilidad (A3/A4 en `docs/ux-admin-recetas.md` §12; sumar tarea de operador: «Cargá los tres archivos de ventas, uno tiene un error: resolvelo»).
