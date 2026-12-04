# PianoFlow — Guía de uso para el operador

Esta guía te acompaña desde que abrís PianoFlow hasta que guardás y revisás el reporte. No necesitás saber programar ni configurar procesos.

**El recorrido habitual es:** entrar → elegir un proceso → cargar los Excel → revisar → procesar → revisar las observaciones → descargar y guardar los resultados.

Los nombres de botones y pantallas de esta guía corresponden a la aplicación actual. Los procesos disponibles dependen de tu sector y tus permisos.

## Índice

1. [Qué hace PianoFlow](#1-qué-hace-pianoflow)
2. [Cómo entrar y orientarte](#2-cómo-entrar-y-orientarte)
3. [Preparar los Excel](#3-preparar-los-excel)
4. [Paso 1: elegir el proceso](#4-paso-1-elegir-el-proceso)
5. [Paso 2: cargar los archivos](#5-paso-2-cargar-los-archivos)
6. [Paso 3: revisar y procesar](#6-paso-3-revisar-y-procesar)
7. [Paso 4: entender y descargar los resultados](#7-paso-4-entender-y-descargar-los-resultados)
8. [Consultar el historial y repetir un proceso](#8-consultar-el-historial-y-repetir-un-proceso)
9. [Caso específico: Estadísticas diarias de Consumo](#9-caso-específico-estadísticas-diarias-de-consumo)
10. [Práctica guiada con archivos de ejemplo](#10-práctica-guiada-con-archivos-de-ejemplo)
11. [Resolver problemas frecuentes](#11-resolver-problemas-frecuentes)
12. [Lista de control para cada ejecución](#12-lista-de-control-para-cada-ejecución)
13. [Crear una receta a partir de tus Excel](#13-crear-una-receta-a-partir-de-tus-excel)

## 1. Qué hace PianoFlow

PianoFlow toma archivos Excel, los revisa y aplica un proceso ya preparado para generar un nuevo Excel. Según el proceso, puede juntar archivos, relacionar registros entre planillas, calcular importes o preparar resúmenes.

Estas son las palabras que vas a encontrar:

| Palabra | Qué significa |
|---|---|
| Proceso o receta | Las instrucciones que PianoFlow tiene preparadas para una tarea, por ejemplo, generar estadísticas. |
| Fuente | Cada tipo de información que necesita el proceso: ventas, turnos, sucursales, etc. Cada fuente tiene su propia zona de carga. |
| Ejecución | Una vez que procesás un conjunto de archivos. Si repetís el proceso, generás otra ejecución. |
| Hoja | Cada pestaña dentro de un Excel. Un mismo archivo puede tener varias. |
| Encabezados | Los títulos de las columnas, como «Sucursal» o «Importe». |
| Inconsistencias | Los problemas, avisos o registros que PianoFlow detectó y que debés revisar. |

**Que un proceso termine significa que terminó el procesamiento. Antes de usar el reporte, revisá su estado, sus cifras y las observaciones.**

## 2. Cómo entrar y orientarte

1. Abrí el navegador y entrá en la dirección de PianoFlow que te haya indicado tu responsable o soporte.
2. Verificá tu nombre y el **Sector** en la parte superior.
3. Si el usuario o sector no corresponde, avisá a soporte antes de cargar archivos.

En una instalación local de prueba, la dirección habitual es `http://localhost:5173`; con la instalación de prueba mediante Docker, es `http://127.0.0.1:8080`. Usalas únicamente si te indicaron que PianoFlow está funcionando en tu propia computadora. Para un acceso compartido, usá la dirección que te hayan entregado.

Si aparece **«Entorno de desarrollo — usuarios ficticios»**, estás en un entorno de prueba. Para practicar, usá los archivos de demostración de la sección 10.

En la barra superior tenés:

| Opción | Para qué sirve |
|---|---|
| **Procesos** | Elegir la tarea que vas a realizar. También podés volver haciendo clic en el nombre PianoFlow. |
| **Historial** | Consultar ejecuciones anteriores, ver su estado y recuperar descargas disponibles. |
| **Ayuda** | Abrir una explicación breve sobre la carga de archivos. |
| **Recetas**, si aparece | Crear o modificar procesos, para usuarios con permiso de autoría. Para ejecutar una tarea existente, entrá por **Procesos**. |

Si aparece **«No tenés procesos habilitados»**, pedí acceso a tu responsable de sector.

## 3. Preparar los Excel

Antes de empezar, reuní los archivos necesarios en una carpeta que puedas encontrar fácilmente.

1. **Confirmá qué tarea y qué período vas a procesar.** Usá las exportaciones correspondientes al corte solicitado por tu sector.
2. **Guardá los archivos en formato `.xlsx`.** Si tenés otro formato, abrilo en Excel y usá **Archivo → Guardar como → Libro de Excel (.xlsx)**, o pedí una nueva exportación en ese formato. Cambiar solamente el nombre o la extensión no convierte un archivo.
3. **Conservá la estructura solicitada.** El nombre de la hoja, la fila de títulos y las columnas deben coincidir con lo que espera el proceso.
4. **Guardá los cambios antes de subirlos.** PianoFlow recibe la versión guardada del archivo.
5. **Conservá los originales.** Si necesitás corregir algo, trabajá sobre una copia o generá una nueva exportación según el procedimiento de tu sector.

Tené en cuenta lo siguiente:

- PianoFlow admite libros `.xlsx` sin macros. No carga directamente `.xls`, `.xlsm`, `.csv` ni PDF.
- Los archivos no deben estar protegidos con contraseña.
- No agregues títulos, filas de presentación o totales a una exportación si el proceso no los solicita.
- Los códigos que necesitan ceros al principio deben conservarse como texto en el archivo de origen. Por ejemplo, `00123` puede ser distinto de `123`.
- PianoFlow no recalcula fórmulas de Excel. Si tu archivo contiene fórmulas, asegurate de haberlo recalculado y guardado en Excel antes de cargarlo; de lo contrario, algunos resultados pueden leerse como vacíos o desactualizados.
- El tamaño y la cantidad de archivos permitidos dependen de la configuración. Respetá los límites que aparecen en la pantalla; si una exportación válida los supera, consultá a soporte.

**No hace falta que todos los archivos tengan el mismo nombre que el ejemplo.** El ejemplo te orienta; lo que se revisa es el formato y el contenido esperado. En cambio, el nombre de una hoja sí puede ser obligatorio.

## 4. Paso 1: elegir el proceso

1. Entrá en **Procesos**.
2. Vas a ver el título **«¿Qué proceso necesitás realizar?»** y una tarjeta por proceso habilitado.
3. Leé el nombre, la descripción y el sector de la tarjeta.
4. Si hay varios procesos, usá **Buscar proceso** para encontrarlos por nombre o descripción.
5. Hacé clic en **Iniciar** en la tarjeta que corresponde.

Se abre **Cargar archivos**, el paso 2 de 4. La elección que acabás de hacer corresponde al paso 1, **Proceso**.

Si no encontrás una tarea, borrá la búsqueda. Si sigue sin aparecer, consultá a tu responsable; no elijas una parecida sin confirmar que sirve para tu trabajo.

## 5. Paso 2: cargar los archivos

### 5.1 Identificar dónde va cada Excel

La pantalla tiene una zona por fuente. Por ejemplo, una para ventas y otra para turnos. Cada zona indica si es **Obligatorio** u **Opcional**.

1. Leé el nombre de la zona.
2. Desplegá **¿Qué archivo tengo que subir?**.
3. Revisá la explicación, el ejemplo de nombre y la hoja esperada, cuando se informa.
4. Identificá el Excel que corresponde a esa zona.

**Cargá cada archivo en su zona.** Un Excel de turnos no reemplaza al de ventas aunque ambos sean archivos Excel.

### 5.2 Cargar un archivo

1. Hacé clic en **Elegir archivo** dentro de la zona correspondiente.
2. En la ventana que se abre, buscá la carpeta donde guardaste el Excel.
3. Seleccioná el archivo y confirmá con **Abrir**, o el botón equivalente de tu computadora.
4. Esperá mientras aparece **Subiendo…** y luego **Revisando…**.
5. Confirmá que se muestra el nombre correcto y revisá el estado final.
6. Repetí estos pasos para las demás fuentes.

También podés arrastrar el archivo desde una carpeta y soltarlo dentro de su zona de carga. En una zona de un solo archivo, cargá uno por vez.

| Estado de la carga | Qué tenés que hacer |
|---|---|
| **Falta cargar** | Elegí el archivo correspondiente. Si la fuente es obligatoria, no podés continuar sin cargarlo. |
| **Subiendo… / Revisando…** | Esperá a que termine. |
| **Cargado** | El archivo pasó los controles de carga. Verificá también su nombre y cantidad de filas. |
| **Cargado con advertencias** | Leé los mensajes. Podés avanzar si no hay bloqueos, pero las observaciones requieren revisión. |
| **Con errores: hay que reemplazarlo** | Leé el motivo, corregí el archivo de origen o elegí la exportación correcta y reemplazalo. |

La revisión inicial controla los archivos. Algunos problemas entre fuentes, como registros sin coincidencia, recién aparecen al procesar.

### 5.3 Reemplazar o quitar un archivo

Si te equivocaste de Excel:

1. Hacé clic en **Reemplazar archivo** en la zona equivocada.
2. Si aparece una confirmación, elegí **Reemplazar**.
3. Seleccioná el archivo correcto y esperá la nueva revisión.
4. Verificá el nombre y el estado.

Si el archivo anterior ya tenía errores, el reemplazo puede abrirse directamente sin pedir confirmación.

Para dejar una zona vacía, usá **Quitar archivo** y confirmá con **Quitar**. Esto lo retira de la carga; no borra el archivo de tu computadora. Los archivos de las otras zonas se conservan.

### 5.4 Cuando una fuente admite varios archivos

Algunos procesos permiten reunir varias planillas de la misma fuente. En ese caso, la zona muestra **Agregar archivos**, el máximo permitido y una lista numerada.

1. Hacé clic en **Agregar archivos**. Podés seleccionar varios en la ventana o agregarlos de a uno. También podés arrastrarlos a la zona.
2. Cargá archivos con la misma estructura: la misma hoja y las columnas que espera esa fuente.
3. Revisá cada elemento de la lista. Los correctos aparecen como **Correcto** o **Correcto con advertencias**; los que fallan muestran el problema.
4. Usá **▲ / ▼** para ordenar los archivos si hace falta. Se procesan en el orden de la lista.
5. Usá **Reemplazar** para cambiar un archivo o **Quitar** para retirarlo y confirmá cuando corresponda.
6. Comprobá el total de filas en archivos correctos.

No agregues dos veces el mismo archivo: puede duplicar información. Si un elemento tiene errores, resolvelo antes de continuar. No quites una parte necesaria del período solo para poder avanzar.

Esta opción solo está disponible en las fuentes que muestran **Agregar archivos**; una fuente de un solo archivo no permite reunir varias planillas desde la pantalla de carga.

### 5.5 Avanzar

Cuando todas las fuentes obligatorias estén cargadas y no haya errores bloqueantes, hacé clic en **Continuar**.

Si el botón no permite avanzar, leé el motivo que aparece debajo. Puede faltar un archivo, haber una revisión en curso o existir un error que debés corregir.

## 6. Paso 3: revisar y procesar

En **Revisar y procesar**, controlá lo que vas a enviar:

1. **Archivos:** que cada nombre corresponda a la fuente, al período y al corte correctos.
2. **Filas detectadas:** que las cantidades tengan sentido para tu tarea. Si esperabas miles y aparecen unas pocas, revisá la exportación antes de avanzar.
3. **Período:** cuando esté disponible, que corresponda a lo solicitado. Si no se informa, comprobalo en el archivo de origen; no significa que PianoFlow haya confirmado el período.
4. **Observaciones:** leé los bloqueos, advertencias y avisos.
5. **Varios archivos:** verificá también que la lista esté completa y ordenada.

| Mensaje | Cómo actuar |
|---|---|
| **Bloqueo** | Debés resolverlo antes de procesar. |
| **Advertencia** | Permite continuar si no hay bloqueos. Leé el motivo y determiná con tu responsable si corresponde seguir. |
| **Aviso** | Aporta información sobre la revisión. Leelo para entender el resultado. |

Si necesitás cambiar algo, usá **Volver a cargar archivos**. Podés corregir una fuente conservando las demás.

Cuando esté todo revisado, hacé clic **una vez** en **Procesar archivos**.

### Mientras se procesa

Vas a ver **En espera de turno** o **Procesando archivos…**. El procesamiento puede tardar unos minutos.

Podés usar **Volver al historial** o salir de la pantalla: la ejecución sigue. Para consultarla después, entrá en **Historial**. No hace falta iniciar otra ejecución para saber si terminó.

Si se corta la conexión después del envío, recuperá la conexión y consultá el historial antes de volver a enviar los mismos archivos.

## 7. Paso 4: entender y descargar los resultados

### 7.1 Leer el estado

| Estado | Qué significa y qué hacer |
|---|---|
| **Terminado** | Terminó sin observaciones detectadas por los controles configurados. Revisá las cifras y descargá el reporte. |
| **Terminado con observaciones** | Se generó el reporte, pero hay registros o controles para revisar. Descargá y revisá **Inconsistencias** antes de usarlo. |
| **Con error** | No se pudo completar el procesamiento y no hay reporte final. Revisá el mensaje y las inconsistencias, si están disponibles. |
| **Vencido** | Los archivos de esa ejecución ya no están disponibles. Necesitás ejecutar el proceso de nuevo. |

En **Historial** también podés encontrar **En espera** y **Procesando**: todavía no son resultados finales.

### 7.2 Entender el resumen

Según el proceso, vas a ver estas cifras:

| Dato | Cómo interpretarlo |
|---|---|
| **Filas procesadas** | Cantidad que informa el proceso como base de su resumen. No tiene por qué ser la suma de filas de todos los Excel. |
| **Emparejadas** | Registros para los que se encontró una coincidencia en otra fuente. |
| **Sin coincidencia** | Registros que no encontraron correspondencia. Revisalos; una ausencia no demuestra que el registro esté bien. |
| **Duplicadas** | Registros con datos de identificación repetidos según los controles del proceso. |
| **Excluidas** | Registros que quedaron fuera del reporte por alguna regla. Consultá el motivo en las inconsistencias. |

Si una cifra figura como **No disponible**, no la interpretes como cero. Tampoco sumes todas las métricas: algunas pueden referirse a los mismos registros.

Si aparece **Detalle por cruce**, revisá cada tarjeta. Un registro puede coincidir en una fuente y no en otra; el resumen general no reemplaza ese detalle.

### 7.3 Descargar los archivos

1. Si hay observaciones, hacé clic primero en **Descargar inconsistencias**.
2. Hacé clic en **Descargar reporte final** para obtener el Excel con el resultado.
3. Buscá los archivos en las descargas de tu navegador o en la carpeta que hayas elegido. Habitualmente es **Descargas**.
4. Abrilos en Excel y comprobá el proceso, la fecha y las hojas generadas.
5. Guardalos en la carpeta de trabajo que corresponda a tu sector, junto con la referencia al período o corte.

El navegador puede pedirte dónde guardar cada descarga. El nombre que genera PianoFlow identifica el proceso y la ejecución; conservá esa referencia para distinguir reportes de distintas corridas.

Si aparece **No disponible en esta ejecución**, no se generó ese archivo. Si la ejecución está vencida, no vas a poder recuperar sus descargas desde PianoFlow.

### 7.4 Cómo leer el Excel de inconsistencias

El archivo tiene tres hojas:

| Hoja | Qué contiene y cómo usarla |
|---|---|
| **Resumen** | Proceso, versión, fecha, ID de ejecución, estado y cifras de control. Sirve para identificar qué ejecución estás revisando. |
| **Observaciones** | Lista de problemas o avisos, su severidad, la fuente o paso, la columna, la cantidad y el código. Empezá por los bloqueos y advertencias. |
| **Detalle** | Referencias para ubicar casos concretos: fuente o paso, número de archivo cuando corresponde, fila de Excel, columna y motivo. |

En una carga de varios archivos, el número de **Archivo** se refiere a la posición de ese archivo en la lista de carga. Podés verificarla en **Archivos usados**, en la pantalla de resultado.

Algunos avisos son generales y no tienen una fila concreta. Si el resumen indica que el detalle se limitó, la hoja **Detalle** no enumera todos los casos: revisá también las cantidades de **Observaciones**.

Para resolver una observación:

1. Ubicá la fuente y el archivo señalados.
2. Revisá la fila y la columna indicadas, cuando estén disponibles.
3. Confirmá la causa en los archivos de origen o con el responsable del proceso.
4. Si corresponde corregir datos, obtené los archivos corregidos y ejecutá el proceso nuevamente.
5. Conservá la referencia de la ejecución revisada y el resultado de esa revisión según el procedimiento de tu sector.

Modificar el Excel descargado no cambia la ejecución guardada en PianoFlow. Para obtener un resultado calculado a partir de datos corregidos, debés volver a procesarlos.

## 8. Consultar el historial y repetir un proceso

### Recuperar una ejecución anterior

1. Hacé clic en **Historial** en la barra superior.
2. Ubicá la ejecución por **Fecha y hora**, **Proceso**, **Estado** y **Usuario**.
3. Si lo necesitás, elegí un estado en el filtro **Estado**. Para volver a ver todo, seleccioná **Todos**.
4. Hacé clic en **Ver estado**, **Ver resultado** o **Ver detalle**, según la situación.
5. Usá **Descargar reporte** para una descarga directa cuando esté disponible. Para descargar inconsistencias, abrí el resultado.
6. Si hay más registros, usá **Mostrar más**.

Las ejecuciones y descargas que podés consultar dependen de tus permisos.

### Ejecutar nuevamente

En un resultado terminado o vencido, **Ejecutar nuevamente** abre una carga nueva: tenés que volver a elegir los archivos. La ejecución anterior conserva su propio registro en el historial.

En una ejecución con error, tenés dos opciones:

- **Reintentar:** vuelve a la revisión con la carga que todavía esté disponible en esa sesión. Revisá los archivos antes de volver a procesar; si faltan o vencieron, cargalos otra vez.
- **Volver a cargar archivos:** inicia una carga nueva para elegir nuevamente los Excel.

Antes de procesar, evitá cerrar o actualizar la pestaña: la carga en preparación no se recupera automáticamente después de una recarga. Después de enviar el procesamiento, la ejecución sí se puede consultar desde el historial.

Las descargas tienen un plazo de disponibilidad. En la configuración predeterminada, las cargas vencen a las 24 horas y los resultados a los 7 días; soporte puede modificar estos plazos. Guardá los resultados necesarios antes de su vencimiento.

## 9. Caso específico: Estadísticas diarias de Consumo

Usá esta sección si en **Procesos** tenés habilitado **Estadísticas diarias de Consumo**.

**Estado de esta receta:** sus reglas actuales están marcadas como **PENDIENTE_VALIDACIÓN_FUNCIONAL** y provienen de un ejemplo ficticio. Confirmá con el responsable del proceso las reglas y los datos que corresponden antes de usar sus reportes para trabajo operativo. Los archivos de práctica de esta guía son ficticios.

### 9.1 Qué archivos necesitás

Este proceso pide tres Excel, todos obligatorios:

| Zona de PianoFlow | Qué archivo cargar | Hoja que debe contener | Fila de encabezados |
|---|---|---|---|
| **Ventas de Cichero** | La exportación de préstamos de Cichero correspondiente al corte solicitado. | `CICHERO` | 1 |
| **Turnos de SAC** | La exportación de turnos de SAC correspondiente al corte solicitado. | `SAC` | 1 |
| **Planilla de sucursales (la completa el operador)** | La planilla con sucursales, presupuestos, días hábiles y datos de atención. | `Sucursales` | 1 |

En la configuración actual, las columnas esperadas son:

- **Cichero:** `CUIT`, `FEC.ALTA`, `CAP.OTORGADO`, `IMP.RETENIDO`, `CT.`, `TASA NOM.`, `CANAL`.
- **SAC:** `CUIL`, `SUCURSAL`, `USUARIO ALTA`.
- **Sucursales:** las nueve columnas de la tabla siguiente.

### 9.2 Completar la planilla de sucursales

Pedí la plantilla correspondiente a tu responsable. Para practicar, hay una [planilla ficticia de sucursales](../fixtures/synthetic/estadisticas_consumo/planilla_sucursales.xlsx).

1. Abrí una copia de la plantilla en Excel.
2. Conservá la pestaña **Sucursales** y los títulos en la fila 1.
3. Completá una fila por sucursal, en el orden en que querés que aparezcan en los informes por sucursal.
4. Completá las nueve columnas. En esta configuración no admiten celdas vacías.
5. Guardá el archivo como `.xlsx` antes de cargarlo.

| Encabezado exacto | Qué completar |
|---|---|
| `Sucursal` | Nombre de la sucursal, consistente con el informado en SAC. |
| `Presupuesto` | Presupuesto asignado, como importe numérico. |
| `Días hábiles del mes` | Cantidad de días hábiles del mes que estás informando. |
| `Días hábiles transcurridos` | Cantidad de días hábiles transcurridos al corte informado. |
| `Días hábiles restantes` | Cantidad de días hábiles que restan según el criterio acordado con el sector. |
| `Logeo Recursos LUA` | Cantidad de recursos informada para esa sucursal. |
| `Atenciones Exitosas` | Cantidad de atenciones exitosas. |
| `Atenciones en Espera` | Cantidad de atenciones en espera. |
| `Tiempo en Espera` | Valor de tiempo de espera, en la unidad acordada con el responsable del proceso. |

Los días hábiles se repiten en cada fila. Usá números enteros para los días, cantidades y tiempo; no escribas textos como «5 días». No reemplaces un dato desconocido por cero: cero debe representar un valor confirmado.

Los días hábiles intervienen en las proyecciones y promedios. Verificá el corte y la coherencia de esos valores con tu responsable; PianoFlow no determina por vos el calendario operativo.

### 9.3 Procesar y revisar las salidas

1. En **Procesos**, buscá **Estadísticas diarias de Consumo** y hacé clic en **Iniciar**.
2. Cargá los tres archivos en sus zonas correspondientes.
3. Esperá la validación de cada uno y hacé clic en **Continuar**.
4. Revisá nombres, cantidades, período disponible y advertencias.
5. Hacé clic en **Procesar archivos** y esperá el resultado.
6. Revisá las inconsistencias y descargá el reporte final.

El reporte final contiene estas hojas:

| Hoja | Qué revisar |
|---|---|
| **Ventas por CPJ** | Sucursales, presupuesto, ventas, cantidades, proyecciones y promedios. |
| **Foto Mediodía** | Préstamos y venta bruta del día considerado por la receta, junto con los datos de recursos y atención de tu planilla. |
| **Cierre del Día** | Totales y desglose por canal, con recursos, préstamos, importes y promedios. |

En la regla actual, el día del informe se toma de la última fecha de alta presente en Cichero. No hay un selector de fecha en el recorrido del operador. Verificá que el archivo tenga el corte correcto: que la hoja se llame **Foto Mediodía** no significa que PianoFlow haya filtrado automáticamente un horario de mediodía.

### 9.4 Practicar este proceso

En la carpeta [de ejemplos de Consumo](../fixtures/synthetic/estadisticas_consumo/) tenés estos archivos:

| Archivo de práctica | Zona donde cargarlo |
|---|---|
| [cichero.xlsx](../fixtures/synthetic/estadisticas_consumo/cichero.xlsx) | Ventas de Cichero |
| [sac.xlsx](../fixtures/synthetic/estadisticas_consumo/sac.xlsx) | Turnos de SAC |
| [planilla_sucursales.xlsx](../fixtures/synthetic/estadisticas_consumo/planilla_sucursales.xlsx) | Planilla de sucursales (la completa el operador) |

Si estás leyendo la guía fuera de la carpeta del proyecto, pedí esos tres archivos al responsable de la capacitación. Para subirlos, necesitás tenerlos guardados en tu computadora.

Con estos ejemplos, el cruce de Cichero con SAC tiene **100 filas emparejadas**. El estado esperado es **Terminado con observaciones**. Revisá los avisos aunque todas esas filas hayan encontrado coincidencia.

## 10. Práctica guiada con archivos de ejemplo

Para aprender el recorrido con dos archivos, usá **Estadísticas de préstamos (demo)**, si está habilitado. No es el mismo proceso que **Estadísticas diarias de Consumo**.

### 10.1 Preparar los archivos

Guardá en una carpeta de tu computadora estos dos Excel ficticios, o pedilos al responsable de la capacitación:

- [ventas_ok.xlsx](../fixtures/synthetic/demo_prestamos/ventas_ok.xlsx).
- [turnos_ok.xlsx](../fixtures/synthetic/demo_prestamos/turnos_ok.xlsx).

### 10.2 Hacer una ejecución completa

1. Entrá en **Procesos**.
2. Buscá **Estadísticas de préstamos (demo)** y hacé clic en **Iniciar**.
3. En **Ventas (archivo de ejemplo)**, elegí `ventas_ok.xlsx`.
4. En **Turnos (archivo de ejemplo)**, elegí `turnos_ok.xlsx`.
5. Esperá a que terminen las revisiones. Deben detectarse **12 filas de ventas** y **11 filas de turnos**.
6. Hacé clic en **Continuar** y revisá los nombres y las cantidades.
7. Hacé clic en **Procesar archivos**.
8. Esperá el estado **Terminado con observaciones**. Es el resultado esperado de esta práctica.
9. Comprobá **12 filas procesadas**, **10 emparejadas** y **2 sin coincidencia** en el resumen.
10. Descargá **Inconsistencias** y revisá las hojas **Resumen**, **Observaciones** y **Detalle**. El ejemplo también incluye un turno sin venta, informado por separado.
11. Descargá el reporte final y abrilo. Debe tener las hojas **Resumen por sucursal** y **Detalle de operaciones**.
12. Entrá en **Historial**, ubicá la ejecución y volvé a abrir su resultado.

Los nombres `ventas_ok` y `turnos_ok` indican que tienen una estructura válida. El ejemplo incluye registros sin coincidencia para que practiques la revisión de observaciones.

### 10.3 Practicar la corrección de una carga

1. Iniciá otra vez **Estadísticas de préstamos (demo)**.
2. Cargá `turnos_ok.xlsx` en su zona.
3. En ventas, cargá [ventas_falta_columna.xlsx](../fixtures/synthetic/demo_prestamos/ventas_falta_columna.xlsx).
4. Verificá que PianoFlow informe que falta la columna **importe** y no permita continuar.
5. Usá **Reemplazar archivo** en ventas y elegí `ventas_ok.xlsx`.
6. Comprobá que el archivo de turnos sigue cargado.
7. Esperá la nueva revisión. Ahora podés continuar y completar el proceso.

Para practicar con varios archivos, el proceso **Estadísticas de préstamos consolidadas (demo)** admite hasta diez archivos en ventas. Usá los archivos de la [carpeta de ejemplos del consolidado](../fixtures/synthetic/demo_consolidado/) de esta manera:

| Zona | Archivos que debés cargar |
|---|---|
| **Ventas (archivo de ejemplo)** | `ventas_parte1.xlsx`, `ventas_parte2.xlsx` y `ventas_parte3.xlsx`, en ese orden, usando **Agregar archivos**. |
| **Turnos (archivo de ejemplo)** | `turnos.xlsx`. |
| **Sucursales (archivo de ejemplo)** | `sucursales.xlsx`. |

Después de revisar y procesar, el reporte contiene las hojas **Resumen por región** y **Detalle de operaciones**. Con estas tres partes de ventas, el detalle tiene **15 operaciones**. Revisá también las observaciones y el detalle de cada cruce.

## 11. Resolver problemas frecuentes

| Qué ves o qué pasó | Qué hacer |
|---|---|
| No aparece el proceso. | Borrá la búsqueda y verificá tu sector. Si sigue sin aparecer, consultá a tu responsable sobre el acceso y la disponibilidad del proceso. |
| El archivo no es un Excel `.xlsx`. | Volvé a exportarlo o guardalo como **Libro de Excel (.xlsx)**. No alcanza con renombrar la extensión. |
| El archivo contiene macros. | Obtené una versión `.xlsx` sin macros. |
| No se puede abrir el archivo. | Verificá que no esté protegido con contraseña. Si está dañado, generá una nueva exportación. |
| Falta una hoja o una columna. | Revisá que elegiste la fuente correcta y la exportación con el formato esperado. No agregues una columna vacía solo para superar la validación. |
| No se encuentran los encabezados. | Revisá si se agregaron o movieron filas arriba de la tabla. Compará con la ayuda de esa fuente o con la plantilla. |
| El archivo está vacío. | Confirmá que contiene registros en la hoja esperada, además de los títulos. |
| Hay valores no válidos. | Revisá el archivo, la columna y las filas indicadas. Corregí u obtené una nueva exportación y reemplazá el archivo. Si es un bloqueo, no podés procesar hasta resolverlo. |
| El archivo pesa demasiado o tiene demasiadas filas. | Verificá que sea la exportación correcta. Si lo es, consultá a soporte antes de recortarlo o dividirlo. |
| Cargaste demasiados archivos. | Revisá la lista y quitá los agregados por error hasta respetar el máximo. Si todos son necesarios, consultá cómo procesar el conjunto completo. |
| **Continuar** o **Procesar archivos** no permite avanzar. | Leé el motivo debajo del botón y los mensajes de cada fuente. Completá las cargas y resolvé los bloqueos. |
| Hay duplicados, registros excluidos o sin coincidencia. | Descargá inconsistencias y revisá los casos con el responsable. No elimines registros sin confirmar la causa. |
| Se cortó la conexión durante una carga. | Recuperá la conexión y volvé a intentar el archivo afectado. Revisá qué archivos siguen cargados. |
| Se cortó la conexión después de procesar. | Consultá **Historial** para recuperar la ejecución antes de enviarla otra vez. |
| La carga pendiente desapareció al actualizar la página. | Volvé a cargar los archivos. Si ya habías enviado el procesamiento, buscá la ejecución en **Historial**. |
| Un archivo cargado venció. | Volvé a cargar el archivo señalado y comprobá que los demás sigan disponibles. |
| La ejecución está vencida. | Usá **Ejecutar nuevamente** y cargá otra vez los Excel. |
| El proceso se actualizó mientras trabajabas. | Volvé a **Procesos**, iniciá la versión disponible y cargá los archivos de nuevo. |
| La ejecución terminó **Con error**. | Leé el mensaje y descargá inconsistencias si hay una descarga disponible. Reintentá si corresponde; si se repite, avisá a soporte. |
| Hay varias ejecuciones en curso y no podés iniciar otra. | Consultá **Historial** y esperá a que termine alguna. |
| No podés descargar un archivo. | Revisá la conexión y que la ejecución no haya vencido. Volvé a abrir el resultado desde **Historial** y reintentá. |
| La sesión venció o no tenés permiso. | Volvé a ingresar según el mecanismo de acceso de tu instalación o pedí acceso a tu responsable. |

### Qué informar a soporte

Indicá:

- Nombre del proceso y fecha y hora aproximada del problema.
- Paso en el que ocurrió y acción que intentaste realizar.
- Texto del mensaje y código de soporte, si aparece.
- Nombre de la fuente y del archivo afectado, cuando corresponda.
- Enlace de la ejecución o su **ID de ejecución**, que podés encontrar en **Resumen** del Excel de inconsistencias si está disponible.

No hace falta copiar datos de clientes para explicar el problema. Si soporte necesita un archivo, usá el canal autorizado de tu organización.

## 12. Lista de control para cada ejecución

### Antes de procesar

- [ ] Estoy en el usuario, sector y proceso correctos.
- [ ] Los archivos corresponden al período y al corte solicitados.
- [ ] Guardé los Excel en `.xlsx` y conservé los originales.
- [ ] Cargué cada archivo en su fuente y completé todas las obligatorias.
- [ ] Si hay varios archivos, no falta ninguno, no repetí partes y el orden es correcto.
- [ ] Revisé las cantidades de filas, el período disponible y todos los mensajes.
- [ ] Resolví los bloqueos y sé cómo tratar las advertencias.

### Antes de dar por terminada la tarea

- [ ] La ejecución terminó y leí su estado final.
- [ ] Revisé las métricas y el detalle por cruce, si aparece.
- [ ] Revisé las inconsistencias y resolví o elevé las observaciones según el procedimiento del sector.
- [ ] Descargué y abrí el reporte final, si se generó.
- [ ] Comprobé las hojas y cifras que necesita mi tarea.
- [ ] Guardé los resultados en la ubicación indicada y puedo identificar la ejecución en el historial.

## 13. Crear una receta a partir de tus Excel

Si tenés habilitada la sección **Recetas**, podés preparar un proceso para usarlo después desde **Procesos**. Para hacerlo, necesitás conocer qué datos relacionar y qué resultado espera tu sector.

### 13.1 Iniciar la receta

1. Entrá en **Recetas** y hacé clic en **Nueva receta**.
2. Completá el nombre y la descripción del proceso.
3. Elegí la forma de redondear los importes según lo acordado con el sector.
4. Hacé clic en **Siguiente** para abrir **Fuentes**.

### 13.2 Cargar Excel y elegir las hojas

1. Hacé clic en **Cargar Excel de muestra** y elegí uno o varios archivos `.xlsx`.
2. PianoFlow lee sus hojas y crea una tarjeta por archivo.
3. En cada tarjeta, elegí **Hoja del Excel**. Los nombres aparecen en una lista: no tenés que escribirlos.
4. Indicá la **Fila donde están los títulos**. Por ejemplo, si hay dos filas de presentación y los nombres de las columnas están en la tercera, escribí **3**. PianoFlow toma los datos desde la fila 4 hacia abajo.
5. Esperá a que aparezcan las columnas detectadas y los ejemplos de datos.
6. Marcá las columnas que necesitás y desmarcá las demás. También podés usar **Seleccionar todas** o **Desmarcar todas**.
7. Hacé clic en **Usar columnas seleccionadas**.
8. Repetí la selección para cada archivo.

**Ver columnas seleccionadas todavía no confirma la selección.** Si aparece **«Falta confirmar la selección»**, pulsá **Usar columnas seleccionadas** en esa fuente. La tarjeta indica una **acción pendiente**, no un error en los datos del Excel. Después de confirmar, aparecen los tipos y las opciones de preprocesamiento y se elimina ese aviso.

Si intentás avanzar con algo pendiente, el resumen indica qué hacer y en qué archivo. **Ir al campo** abre la fuente o el panel de la columna si está plegado, desplaza la pantalla hasta el control correspondiente y lo resalta.

Para trabajar con dos hojas del mismo libro, usá **Usar otra hoja de este Excel**. Se agrega una fuente con el mismo archivo: elegí la otra hoja e indicá su fila de títulos. Podés relacionar esas fuentes igual que las de archivos distintos.

Si detectaste la fila equivocada, cambiá el número y revisá las nuevas columnas antes de aplicarlas. Si un título está repetido, corregilo en el Excel y usá **Cambiar Excel de muestra** para cargar la versión corregida. Las columnas sin título se omiten y se informa cuáles son.

### 13.3 Revisar los tipos y el preprocesamiento

Debajo de la selección aparece **Tipos y preprocesamiento de las columnas**.

- Las columnas nuevas se incorporan como **Texto / Identificador**, para conservar códigos y ceros iniciales.
- Para sumar o calcular importes, elegí **Importe / decimal** y, en **Editar**, indicá los decimales y separadores del archivo.
- Para fechas, elegí **Fecha** y, en **Editar**, marcá los formatos aceptados.
- Para cantidades enteras, elegí **Número entero**.
- En cada columna de texto, **Preprocesar celdas** abre las reglas que se aplican antes del cruce. Elegí solo las columnas que necesitás modificar; cada una tiene su propia configuración.

Marcá las casillas de las limpiezas que necesitás, tanto para preprocesar como para posprocesar:

| Opción | Ejemplo |
|---|---|
| **Dejar solo los números** | `00-123.4` → `001234`. Conserva los ceros iniciales. |
| **Quitar guiones** | `AB-123` → `AB123`. Conserva las letras. |
| **Pasar a mayúsculas** | `Ana Perez` → `ANA PEREZ`. |
| **Pasar a minúsculas** | `ANA PEREZ` → `ana perez`. |
| **Primera Letra En Mayúscula** | `aNA peREZ` → `Ana Perez`. |

También podés quitar espacios o acentos, reemplazar texto, quitar caracteres específicos o conservar una cantidad de caracteres. Las reglas se aplican en el orden de la lista: podés moverlas o quitarlas. En **Probá con un ejemplo**, escribí un texto ficticio para ver el **Antes → Después**.

La limpieza configurada en una columna se aplica al leer la fuente. Si volvés a detectar columnas, las que conservan su título mantienen sus tipos y limpiezas. Si quitás una columna que usan otros pasos o salidas, PianoFlow pide confirmación y vas a tener que corregir esas referencias.

**Cargar varios Excel de muestra crea varias fuentes.** Si lo que necesitás es juntar varios archivos con la misma hoja y estructura en una sola fuente, activá **Acepta varios archivos** en esa fuente y configurá la cantidad máxima. Después, durante la prueba o ejecución, cargá allí todos los archivos que deban apilarse.

### 13.4 Elegir las columnas para cruzar y transformar valores

1. Avanzá a **Combinaciones**.
2. Usá **Agregar paso → Cruzar**.
3. Elegí la fuente principal y la fuente donde buscar los datos. Si ya agregaste una transformación, también podés elegir su resultado.
4. Agregá una clave y elegí una columna de cada lado en las listas. Por ejemplo, **Documento** de una hoja y **CUIL** de otra, siempre que tu sector haya confirmado que representan el mismo dato. Los títulos no necesitan ser iguales; los tipos deben ser compatibles.
5. Abrí **Limpiar las claves del cruce…** y marcá las casillas que necesitás, por ejemplo **Quitar guiones**. Al agregar limpiezas nuevas, **Aplicar también la limpieza al resultado** queda marcada: el valor limpio se usa tanto para cruzar como en el reporte y en los pasos siguientes. Si la desmarcás, la limpieza sirve solo para encontrar coincidencias y el reporte conserva el texto original.
6. Completá las preguntas sobre filas sin pareja, repeticiones y cantidad de coincidencias esperadas.
7. Elegí qué columnas de la segunda fuente querés incorporar al resultado.

Para transformar valores **antes del cruce**, agregá un paso **Limpiar valores** que use la fuente y elegí ese resultado como entrada del cruce. Para transformar valores **después**, agregá otro paso **Limpiar valores** cuya entrada sea el resultado del cruce. También siguen disponibles **Filtrar**, **Quitar duplicados**, **Calcular**, **Agregar columna fija** y **Completar vacíos**.

Los pasos se ejecutan de arriba hacia abajo. Cada paso debe aparecer después de la fuente o el resultado que utiliza.

**Si una receta guardada muestra guiones en el resultado:** entrá en la clave del cruce, marcá **Aplicar también la limpieza al resultado**, guardá y volvé a probar. Las recetas anteriores conservan su configuración hasta que elijas cambiarla. En **Salidas**, comprobá que la hoja use el resultado del cruce o del paso de limpieza, en vez de la fuente original.

### 13.5 Preparar el reporte, probar y publicar

1. En **Salidas**, definí el nombre base del reporte, cómo mostrar los vacíos y las hojas que querés generar.
2. En cada hoja de salida, elegí de qué fuente o paso toma los datos y agregá sus columnas desde la lista.
3. Avanzá a **Revisar, probar y publicar** y guardá el borrador si hay cambios pendientes.
4. Cargá los archivos de prueba en las zonas que muestra esa pantalla y ejecutá la prueba. Los Excel de muestra usados para detectar la estructura no reemplazan esta carga.
5. Al terminar, PianoFlow abre automáticamente la **Vista previa del resultado**, dentro de la misma pantalla. Revisá el reporte y las inconsistencias sin tener que descargar los Excel. La prueba técnica no reemplaza la validación de las reglas y del resultado con el sector.
6. Cuando la prueba de la versión actual sea satisfactoria y hayas revisado el resultado, usá **Publicar versión** y confirmá.

En la vista previa:

- **Archivo de la vista previa** permite alternar entre **Reporte final** e **Inconsistencias**.
- **Hoja de la vista previa** permite elegir cualquier hoja del archivo generado.
- La tabla muestra los encabezados, los valores y el número de fila de Excel. Las fechas, los importes y los porcentajes se presentan con sus formatos básicos.
- **Filas siguientes / Filas anteriores** permiten recorrer los datos de a 50 filas. También podés desplazar la tabla horizontalmente para ver más columnas.
- Si la vista previa no se puede cargar, usá **Reintentar vista previa**. Si la prueba pertenece a una versión anterior de la receta, aparece un aviso para que vuelvas a probar los cambios.

Los botones de descarga siguen disponibles debajo de la tabla cuando necesitás guardar los archivos.

La receta publicada queda disponible en **Procesos**. Las siguientes ejecuciones usan la hoja, fila de títulos y columnas que configuraste. Si dos fuentes usan hojas del mismo libro, durante la ejecución cargá ese libro en cada una de sus zonas.

### 13.6 Posprocesar únicamente algunas columnas del resultado

1. Entrá en **Salidas** y ubicá la hoja y la columna que querés modificar.
2. En esa columna, hacé clic en **Posprocesar celdas**.
3. Marcá las limpiezas que necesitás. Podés usar reglas diferentes para cada columna: por ejemplo, **Dejar solo los números** en un código y **Pasar a mayúsculas** en un nombre.
4. Verificá el antes/después con un ejemplo. Para desactivar todas las reglas de esa columna, usá **Quitar posprocesamiento**.
5. Guardá el borrador y volvé a probar la receta. La vista previa mostrará el resultado con esas reglas aplicadas.

El posprocesamiento se aplica después de los cruces y cálculos, solo a esa columna de esa hoja. Las columnas sin reglas conservan sus valores. Si otra hoja usa el mismo resultado, podés dejarla sin posprocesar o configurarle otras reglas.

Las limpiezas de texto se ofrecen para **Texto / Identificador**. Los importes y fechas conservan sus opciones de formato. Si una limpieza deja una celda sin ningún carácter, revisá la observación de la prueba antes de usar el reporte.

Los archivos de muestra y sus vistas previas se conservan mientras seguís en el editor, incluso al cambiar de paso. Si cerrás o actualizás la página, la receta guardada conserva su configuración; para volver a detectar hojas o columnas necesitás adjuntar una muestra nuevamente.
