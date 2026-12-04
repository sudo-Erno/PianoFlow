# PianoFlow — UX del asistente de recetas (administrador / analista funcional)

Estado: borrador v0.1. Idioma: español (Argentina), voseo. Contrato de referencia: ADR-0015 (§1, §2, §4). Complementa `docs/ux-flow.md` (operador).

> Este documento define experiencia y textos, no reglas de negocio. Cualquier valor de ejemplo (nombres de fuentes, columnas, filas) es ficticio. Reglas, claves y políticas reales: `PENDIENTE_VALIDACIÓN_FUNCIONAL`.

## 1. Perfil y principios

Persona: analista funcional del sector. Domina Excel (hojas, encabezados, filtros, BUSCARV). **No** conoce JOIN, cardinalidad, JSON ni tipos de datos de programación.

1. Todo se dice en términos de Excel: «archivo», «hoja», «fila de títulos», «columna», «pasos».
2. **Sin valores por defecto en políticas de negocio**: duplicados, faltantes, tipo de cruce y redondeo los elige el admin (ADR-0015 §4). El selector arranca en «Elegí una opción» y el paso no se puede dar por completo hasta elegir.
3. El admin nunca ve nombres de campos del JSON, ni trazas de pydantic. Ve `message_es` del backend. «Vista avanzada (JSON)» es secundaria y está escondida.
4. Una acción primaria por pantalla (indicada en cada wireframe).
5. Lo que se publica es inmutable: la UI lo dice claramente y ofrece «Crear nueva versión».
6. Estado = texto + icono + color. Nada depende del color.
7. Probar no es aprobar: la prueba técnica no reemplaza la validación funcional del sector (`functional_validation` sigue `pending`). La pantalla de publicación lo recuerda.

## 2. Mapa de pantallas

```
/admin/recetas (listado)
    ├─ «Nueva receta» ───────────┐
    ├─ «Editar borrador» ────────┤
    └─ «Crear nueva versión» ────┴─> Asistente /admin/recetas/{id}/versiones/{v}/editar
                                        1 Datos generales
                                        2 Fuentes
                                        3 Combinaciones
                                        4 Salidas
                                        5 Revisar, probar y publicar
                                        (lateral: Vista avanzada (JSON))
Navegación: Procesos | Historial | Administración (solo rol admin)
```

Historias de usuario:
- Como analista, quiero crear un proceso describiendo mis archivos en Excel para no escribir configuración técnica.
- Como analista, quiero que me expliquen en palabras qué hace cada tipo de cruce, con un ejemplo, antes de elegir.
- Como analista, quiero probar la receta con archivos de prueba exactamente como los va a subir el operador.
- Como analista, quiero saber por qué no puedo publicar y qué me falta.
- Como analista, quiero modificar un proceso publicado sin afectar las ejecuciones ya hechas ni a los operadores hasta que publique.
- Como analista, quiero que no se pierda mi trabajo si otra persona edita el mismo borrador.

## 3. Listado `/admin/recetas`

Acción primaria: **«Nueva receta»**.

```
Recetas del sector Préstamos                                  [ Nueva receta ]
Buscar: [____________]   Estado [Todos ▾]

| Nombre                      | Estado             | Versión | Autor   | Última modificación | Acciones          |
|-----------------------------|--------------------|---------|---------|---------------------|-------------------|
| Estadísticas de préstamos   | ✔ Publicada        | v2      | M. Pérez| 28/11/2026 10:15    | Crear nueva versión · Probar · Retirar |
| Estadísticas de préstamos   | ✎ Borrador         | v3      | M. Pérez| 30/11/2026 09:02    | Editar borrador · Probar · Publicar · Descartar borrador |
| Estadísticas de préstamos   | ⊘ Retirada         | v1      | L. Gómez| 02/11/2026 16:40    | Ver · Crear nueva versión |
```

- Una fila por versión, agrupadas por receta (receta como encabezado expandible en pantallas chicas → tarjetas).
- Estado siempre con texto: «Borrador», «Publicada», «Retirada». Ayuda corta por estado (tooltip + texto accesible): Borrador = «Solo la ven los administradores del sector. Se puede editar.»; Publicada = «La usan los operadores. No se puede editar»; Retirada = «Ya no se ofrece a operadores. Se conserva para auditoría.»
- Acciones según estado (las no aplicables no se muestran):

| Estado | Acciones |
|---|---|
| Borrador | Editar borrador, Probar, Publicar (aria-disabled con motivo si falta prueba), Descartar borrador |
| Publicada | Crear nueva versión, Probar (solo lectura de la versión, ver §9), Retirar |
| Retirada | Ver, Crear nueva versión |

- «Crear nueva versión» copia la última publicada (o la versión elegida) en un borrador. Si ya hay uno: `DRAFT_EXISTS` (ver §8) con botón «Ir al borrador».
- Receta de ejemplo cargada por el sistema (seed): etiqueta «De ejemplo». Se puede usar como base («Crear nueva versión»), no editar.
- Estado vacío: «Todavía no hay recetas en tu sector. Creá la primera para que los operadores puedan usarla.» [Nueva receta].
- Cargando: «Cargando recetas…». Error de red: `NETWORK_ERROR` con «Reintentar».

Confirmaciones (verbo concreto, nunca «Aceptar», foco inicial en el botón no destructivo):
- **Descartar borrador**: «¿Descartar el borrador v3 de “Estadísticas de préstamos”? Se pierden los cambios sin publicar. Esta acción no se puede deshacer.» [Descartar borrador] [Cancelar]. Si tiene pruebas, aclara: «Los resultados de pruebas se conservan en el historial de pruebas hasta su vencimiento.»
- **Retirar**: «¿Retirar la versión v2? Los operadores dejarán de ver “Estadísticas de préstamos” hasta que publiques otra versión. Las ejecuciones anteriores no se modifican.» [Retirar versión] [Cancelar]. (Solo se muestra «hasta que publiques otra versión» si no hay otra publicada.)
- **Publicar**: ver §7.5.
- Nunca hay «Eliminar» sobre versiones publicadas o retiradas.

## 4. Asistente: estructura común

```
Nueva receta · Borrador v1            ● Cambios sin guardar        [ Guardar borrador ]
[1 Datos generales ✔]─[2 Fuentes ●]─[3 Combinaciones]─[4 Salidas]─[5 Revisar y publicar]
                                          Vista avanzada (JSON)  (enlace secundario)
```

- Barra de pasos como lista ordenada, `aria-current="step"`, navegable libremente (el admin puede saltar). Cada paso muestra ✔ (completo) / ⚠ (con avisos) / ✖ (con errores) **con texto accesible** («Paso 2, Fuentes: con errores»).
- Acción primaria de cada paso: **«Siguiente»** (paso 5: «Publicar», con las reglas de §7.5). «Atrás» y «Guardar borrador» son secundarias.
- Resumen de errores al tope del paso con enlaces a cada campo (`role="alert"` solo tras intentar avanzar).

### 4.1 Guardado: decisión

**Decisión: guardado explícito («Guardar borrador») + guardado automático al pasar de paso (Siguiente/Atrás/ir a otro paso). Sin autoguardado por tecla ni temporizador.**

Justificación:
- Cada `PUT` cambia `definition_sha256` e invalida la prueba previa (ADR-0015 §2). Un autoguardado continuo haría perder la prueba por cambios intermedios y generaría ruido de auditoría (`recipe.draft_updated`).
- El control optimista (`If-Match` → `EDIT_CONFLICT`) funciona mejor con pocos guardados en momentos claros: el conflicto se detecta al guardar, no en medio de la escritura.
- Un borrador puede estar incompleto: se puede guardar con errores de validación (hace falta confirmar con backend, ver §11), pero **no se puede probar ni publicar**.
- Protección contra pérdida: indicador visible «● Cambios sin guardar» (texto, no solo color), aviso del navegador al cerrar con cambios pendientes, y tras guardar «✔ Guardado a las 09:02».
- Fallo al guardar por red: se conserva todo lo escrito en pantalla y se muestra `NETWORK_ERROR` con «Reintentar guardado».

Validación en vivo: al salir de un campo (blur) y con retardo corto al editar (≈500 ms), el asistente llama a `POST /admin/recipes/validate` (no guarda). Los errores se muestran **junto al campo** con `message_es` del backend, asociados por `aria-describedby`, ubicados por `path` (el frontend mapea `path` → campo; si no encuentra campo, lo muestra en el resumen del paso correspondiente). Mientras valida: «Revisando…» (anunciado en región `aria-live="polite"`). Los avisos de campos aún no tocados no se muestran hasta intentar avanzar (evita pantallas rojas al empezar).

### 4.2 Vista avanzada (JSON)
- Enlace secundario «Vista avanzada (JSON)» en la barra del asistente, no en la navegación principal. Abre un panel/pantalla con el JSON editable, aviso: «Es para personas con conocimientos técnicos. Los cambios se validan igual y pueden modificar lo que ves en los pasos.» y el mismo guardado/validación.
- Si el JSON es inválido, no se puede volver al asistente: «No se puede mostrar en los pasos hasta corregir: {message_es}». El JSON del admin nunca llega a vistas de operador.

## 5. Paso 1 — Datos generales

Acción primaria: «Siguiente».

```
Paso 1 de 5 · Datos generales

Nombre del proceso *        [ Estadísticas de préstamos                  ]
  Es lo que van a ver los operadores. Máximo 80 caracteres.
Descripción en una frase *  [ Cruza ventas con turnos y arma el reporte. ]
  Aparece en la tarjeta del proceso.
Identificador               [ estadisticas-prestamos ]  (se sugiere desde el nombre)
  Se usa internamente y no se puede cambiar después de guardar la primera versión.
  [ Cambiar ]
Sector                      Préstamos  (lo define tu usuario; no se elige)

[ Atrás ]  [ Guardar borrador ]                                [ Siguiente ]
```

- Identificador sugerido en minúsculas, sin acentos ni espacios; editable hasta el primer guardado. Si ya existe: `RECIPE_ID_TAKEN` junto al campo (el guardado inicial del paso 1 es el `POST` que crea la receta).
- El sector se muestra de solo lectura (lo fija el servidor).

## 6. Paso 2 — Fuentes

Acción primaria: «Siguiente» (habilitada con al menos una fuente; errores de la fuente impiden avanzar).

El recorrido principal empieza con **Cargar Excel de muestra** (selección de uno o varios archivos). Se genera una tarjeta por Excel, hasta 10 fuentes. Cada tarjeta permite:

1. Elegir **Hoja del Excel** en un selector cuyos nombres provienen del libro cargado; las hojas ocultas se identifican.
2. Escribir **Fila donde están los títulos** (contada desde 1). Se aclara que los datos empiezan en la fila siguiente.
3. Ver automáticamente las columnas de esa fila y ejemplos de hasta cinco filas siguientes. La lectura se actualiza al cambiar la hoja o el encabezado y descarta respuestas atrasadas.
4. Seleccionar columnas con casillas o **Seleccionar todas / Desmarcar todas**, y confirmar con **Usar columnas seleccionadas**.
5. Ajustar los tipos y el preprocesamiento de las columnas seleccionadas. Las nuevas se incorporan como texto para preservar identificadores. Las columnas conservadas mantienen nombre interno, tipo y limpiezas; quitar columnas usadas por pasos o salidas requiere confirmación.
6. Usar **Usar otra hoja de este Excel** para generar otra fuente con el mismo archivo de muestra, su propia hoja y su propia fila de títulos.

No se puede avanzar a Combinaciones, Salidas o Publicación mientras una muestra no termine de leerse o su selección no esté aplicada. Los encabezados duplicados no se pueden seleccionar; los vacíos se omiten con un aviso. La receta guarda la configuración, no las celdas de muestra. Al volver entre pasos del editor se conserva la muestra; después de recargar la página hay que volver a adjuntarla si se quiere detectar otra estructura.

La selección sin aplicar se presenta como **acción pendiente**, con un aviso junto al botón y el nombre de la fuente en el resumen. No se duplica con el error genérico de columnas vacías. **Ir al campo** abre la fuente y los ajustes de la columna cuando corresponde, enfoca el control indicado y lo resalta temporalmente. Los errores reales de lectura o estructura siguen mostrando su motivo y la acción para corregirlos.

Las limpiezas de entrada, las limpiezas solo para comparar y los pasos de transformación antes/después de un cruce siguen disponibles. Un cruce ofrece las columnas elegidas de cada fuente, aunque sus títulos sean distintos.

En cada columna de texto, **Preprocesar celdas** abre directamente sus reglas de entrada. El editor de limpiezas ofrece una única lista de casillas para solo números, quitar guiones, mayúsculas, minúsculas y primera letra de cada palabra; no duplica esas opciones con botones. Cada columna conserva su lista independiente, orden de aplicación y ejemplo de antes/después.

**Agregar fuente manualmente** conserva la alternativa de configuración sin muestra. El siguiente esquema describe esa alternativa y los ajustes de tipos compartidos con la importación:

```
Paso 2 de 5 · Fuentes: ¿qué archivos va a cargar el operador?

+- Fuente 1 de 2 ----------------------------------------- [ Subir ▲ ][ Bajar ▼ ][ Quitar ] -+
| Nombre visible para el operador *   [ Ventas de Cichero (demo) ]                            |
| Ayuda para el operador *            [ Exportación de ventas del día. Bajala desde …       ] |
|   Se muestra en «¿Qué archivo tengo que subir?». Máximo 300 caracteres.                     |
| Hoja del Excel *                    [ Ventas ]                                              |
| Fila donde están los títulos *      [ 1 ]   «Contá desde arriba: 1 es la primera fila».     |
| [ ] Acepta varios archivos         (ver abajo)                                             |
|                                                                                             |
| Columnas del archivo                                                                        |
|  +---+---------------------+----------------+--------------------+-------+-------+--------+|
|  | # | Título en el Excel *| Nombre interno | Tipo *             | Oblig.| Puede | Limpieza|
|  |   |                     | (sugerido)     |                    |       | vacía |        |
|  | 1 | Nº Operación        | operacion_id   | Texto/Identificador| [x]   | [ ]   | Editar |
|  | 2 | Sucursal            | sucursal       | Texto/Identificador| [x]   | [ ]   | Editar |
|  | 3 | Importe             | importe        | Importe / decimal  | [x]   | [ ]   | Editar |
|  +---+---------------------+----------------+--------------------+-------+-------+--------+|
|  [ Agregar columna ]                                                                        |
+---------------------------------------------------------------------------------------------+
[ Agregar fuente ]

[ Atrás ]  [ Guardar borrador ]                                                  [ Siguiente ]
```

Campos:
- **Nombre visible** (`label`): como lo ve el operador. Debe ser único entre fuentes.
- **Ayuda para el operador**: texto breve. Aviso si queda vacío: «El operador va a ver la zona de carga sin explicación.» (advertencia, no bloqueo).
- **Hoja**: texto exacto de la pestaña. Ayuda: «Tiene que coincidir con el nombre de la pestaña, incluidas mayúsculas y espacios.»
- **Fila de títulos**: número ≥ 1. Ayuda: «No asumimos que sea la primera fila.» Nunca prellenada con inferencia.
- **Columnas**: se ingresan por **título tal cual aparece en el Excel**. El **nombre interno** se sugiere automáticamente (minúsculas, sin acentos, espacios → guion bajo, «Nº Operación» → `n_operacion`; se desambigua con sufijo si colisiona) y se puede editar en «Editar». El admin lo ve como «nombre en la receta». Los pasos posteriores muestran **el título legible** (no el interno) y mapean por detrás.
- **Importar títulos desde un Excel de ejemplo** (opcional, atajo): el admin sube un archivo de prueba, elige hoja y fila de títulos, y la app propone la lista de columnas con tipo «Texto/Identificador» por defecto marcado «Revisá el tipo». No infiere claves ni políticas. (Si no entra en el MVP se omite; no afecta el contrato.)
- **Tipo en lenguaje claro** (sin valor prellenado en tipos con significado financiero: obliga a elegir):

| Opción visible | Qué configura | Opciones extra |
|---|---|---|
| Texto / Identificador | Valor tal cual, como texto (códigos, números de operación, CUIL) | Ayuda: «Usalo para códigos aunque parezcan números: así no se pierden ceros ni se redondean.» |
| Número entero | Cantidades sin decimales | — |
| Importe / decimal | Valores con decimales | Cantidad de decimales *, separador decimal que trae el archivo * («coma» / «punto») |
| Fecha | Fechas | Formato(s) aceptados *: «día/mes/año», «año-mes-día», «celda de fecha de Excel» (se pueden marcar varios) |

- **Obligatoria**: «El archivo tiene que tener esta columna». **Puede estar vacía**: «Se admiten filas sin valor». Si es obligatoria pero puede estar vacía, la ayuda aclara la diferencia. Las filas vacías en una columna usada como clave de cruce se tratan según la política elegida en el paso 3 (no se decide acá).
- **Limpiezas** (casillas en un panel «Editar», en orden fijo y mostrado): «Quitar espacios al principio y al final», «Pasar a mayúsculas», «Pasar a minúsculas», «Quitar ceros a la izquierda», «Quitar acentos». Ayuda de cada una con ejemplo de 1 línea (« 00123 » → «123»). Solo opciones del catálogo permitido; ninguna expresión libre.

**«Acepta varios archivos»** (`multiple`):

```
[x] Acepta varios archivos
    Cantidad máxima de archivos *   [ 20 ]   (de 2 a 50)
    Agregar una columna que indique de qué archivo viene cada fila
        [x] Sí   Nombre de la columna: [ archivo_origen ]
    Todos los archivos tienen que tener la misma hoja, la misma fila de títulos y las
    mismas columnas. El operador los carga y se apilan en el orden en que los suba.
```

- La columna «número de archivo» contiene 1, 2, 3… (no el nombre del archivo, por privacidad). La ayuda lo dice: «Va a mostrar “1”, “2”… según el orden de carga, no el nombre del archivo.»
- Error `TOO_MANY_FILES` aplica al operador (ver §8) y al admin en la prueba.

Errores típicos (de `message_es`, ejemplos): «La columna “Importe” está repetida en “Ventas”.» / «Falta indicar la hoja de “Ventas”.»

Estados: vacío («Todavía no definiste ninguna fuente. Agregá la primera para empezar.» [Agregar fuente]); fuente con errores muestra ✖ y cantidad en el encabezado plegado.

## 7. Paso 3 — Combinaciones

En cada clave de texto, **Limpiar las claves del cruce…** abre el editor de casillas. **Aplicar también la limpieza al resultado** determina si el valor limpio se conserva en la salida del cruce y en los pasos posteriores. Al agregar reglas a una clave sin limpiezas, queda marcada; las recetas existentes mantienen su elección. Desmarcada, se conserva la comparación sobre valores limpios y el reporte muestra los originales. Las reglas que necesitan parámetros conservan los botones para agregar instancias configurables.

Acción primaria: «Siguiente». Acción de lista: «Agregar paso».

### 7.1 Lista ordenada y diagrama

```
Paso 3 de 5 · Combinaciones: ¿qué querés hacer con los archivos?

Flujo de la receta
  [Ventas de Cichero] ─┐
                       ├─> (1) Cruce con turnos ─┐
  [Turnos George]     ─┘                          ├─> (2) Cruce con sucursales ─> Resultado final
  [Sucursales]       ─────────────────────────────┘

Pasos                                                       [ Agregar paso ▾ ]
 1. Cruzar · «Cruce con turnos»        Ventas + Turnos       ✔   [ Editar ][ ▲ ][ ▼ ][ Quitar ]
 2. Cruzar · «Cruce con sucursales»    Cruce con turnos + Sucursales  ✖ [ Editar ][ ▲ ][ ▼ ][ Quitar ]
```

- Cada paso es una tarjeta con **nombre legible** (`label` ≤ 60) y tipo. El `id` interno se genera desde el nombre y no se muestra.
- **Diagrama de flujo textual/SVG** generado desde los pasos; debe tener alternativa en texto (la lista numerada de arriba cumple ese papel y es la fuente de verdad accesible: «Paso 2: Cruce con sucursales. Entradas: Cruce con turnos y Sucursales»). Se resalta en el diagrama el paso en edición. Los diagramas se actualizan con la validación.
- Un paso solo puede tomar entradas **de fuentes o de pasos anteriores** (ADR-0015 §1.1). Si el admin sube un paso por encima de otro del que depende: se bloquea el movimiento con mensaje «“Cruce con sucursales” usa el resultado de “Cruce con turnos”, que tiene que ir antes.» (no se permite y se informa; el backend lo rechazaría igual).
- **Reordenar por teclado (obligatorio)**: botones «Subir paso» y «Bajar paso» en cada tarjeta (con `aria-label` «Subir “Cruce con turnos” a la posición 1»). Se puede sumar drag-and-drop como atajo opcional, nunca como única vía. Tras mover, anuncio `aria-live`: «“Cruce con turnos” ahora es el paso 1 de 2» y el foco queda en el botón movido.
- «Quitar» pide confirmación si otro paso usa su resultado: «¿Quitar “Cruce con turnos”? “Cruce con sucursales” lo usa y quedará con errores.» [Quitar paso] [Cancelar].
- Estado vacío: «Todavía no hay pasos. Si solo necesitás el archivo tal cual, pasá al siguiente paso. Si no, agregá un paso.» [Agregar paso].

### 7.2 Menú «Agregar paso» (tarjetas)

| Tarjeta | Texto de ayuda | Corresponde a |
|---|---|---|
| Apilar | «Juntar archivos o resultados con las mismas columnas, uno debajo del otro.» | `union` |
| Cruzar | «Buscar en un archivo los datos de otro, como un BUSCARV, usando una o más columnas en común.» | `join` |
| Filtrar | «Quedarse solo con las filas que cumplen una condición.» | `filter` |
| Quitar duplicados | «Eliminar filas repetidas según las columnas que elijas.» | `deduplicate` |
| Resumir | «Agrupar y sumar, contar o promediar, como una tabla dinámica.» | `group_by`/`aggregate` |
| Calcular | «Crear una columna nueva con una cuenta entre columnas.» | `calculate` |

Cada paso tiene: **Nombre del paso** (obligatorio, sugerido, p. ej. «Cruce con turnos»), **Qué usa como entrada** (selector) y la configuración propia.

**Selector de entradas**: lista desplegable agrupada, con nombres legibles:
```
Entrada principal *   [ Elegí una opción ▾ ]
   Fuentes
     Ventas de Cichero (demo)
     Turnos George (demo)
   Resultados de pasos anteriores
     Cruce con turnos
```
Solo aparecen fuentes y resultados de pasos anteriores a este en la lista. Para «Apilar»: selección múltiple (2 a 10) con orden visible y reordenable (mismos botones ▲▼); aviso: «Los archivos o resultados que apilás tienen que tener exactamente las mismas columnas y los mismos tipos. El orden de las filas será el de esta lista.»

### 7.3 «Cruzar»: lenguaje claro

```
Paso: Cruzar

Nombre del paso *               [ Cruce con turnos ]
Datos principales (los que querés conservar) *   [ Ventas de Cichero (demo) ▾ ]
Buscar los datos en *                            [ Turnos George (demo) ▾ ]

¿Con qué columnas se reconocen las filas? *
   Columna de «Ventas de Cichero»        =   Columna de «Turnos George»
   [ Nº Operación ▾ ]                    =   [ Nº Operación ▾ ]      [ Quitar ]
   [ Agregar otra columna en común ]   (para claves de varias columnas)
   Aviso: que dos columnas se llamen parecido no prueba que signifiquen lo mismo.
   Confirmalo con el sector. PENDIENTE_VALIDACIÓN_FUNCIONAL

¿Qué hacer con las filas de «Ventas» que no encuentran pareja en «Turnos»? *   (¿qué significa?)
   ( ) Conservarlas igual, con los datos de Turnos vacíos
   ( ) Quedarme solo con las filas que coinciden
   Sin opción elegida por defecto.

¿Cuántas filas de «Turnos» puede tener cada fila de «Ventas»? *   (¿qué significa?)
   ( ) Como máximo una (cada operación aparece una sola vez en Turnos)
   ( ) Puede haber varias
   ( ) Debe haber exactamente una   (según cardinalidad disponible)

¿Qué hacer cuando una fila de «Ventas» no encuentra pareja? *   (¿qué significa?)
   ( ) Avisar y seguir: queda en «Inconsistencias»
   ( ) Frenar el proceso: el operador no puede procesar
   ( ) Ignorarla sin avisar (no recomendado)  <- solo si el backend la admite; ver nota

¿Qué hacer si la columna en común está repetida en «Turnos»? *   (¿qué significa?)
   ( ) Avisar y seguir: queda en «Inconsistencias»  (no se usan esas filas para completar)
   ( ) Frenar el proceso
   ( ) …según las políticas admitidas por el motor
```

Mapeo de frases a contrato (el contrato final lo fija `recipe-spec.md`; el asistente solo muestra las opciones que el motor admite, y todas obligan a elegir):

| Pregunta | Campo | Frases por opción |
|---|---|---|
| Qué hacer con filas sin pareja | `how` | `left` «Conservar todas las filas de {Principal} aunque no encuentren pareja en {Otro}» · `inner` «Conservar solo las filas que coinciden» |
| Cuántas filas de «{Otro}» puede tener cada fila de «{Principal}» | `cardinality` | `N:1` «Cada fila de {Principal} debe encontrar como máximo una fila en {Otro}» · `1:1` «Cada fila de {Principal} encuentra una sola fila en {Otro} y viceversa» · `1:N` «Cada fila de {Principal} puede encontrar varias filas en {Otro}» |
| Qué hacer con sin pareja | `on_unmatched` | «Avisar y seguir (queda en Inconsistencias)» · «Frenar el proceso» |
| Qué hacer con claves repetidas | `on_duplicate_key` | «Avisar y seguir (queda en Inconsistencias)» · «Frenar el proceso» · otras políticas del motor |

Notas:
- «Sin valores por defecto»: los 4 grupos de opciones empiezan sin selección; «Siguiente» queda con `aria-disabled` y el motivo «Falta elegir qué hacer con las filas sin pareja en “Cruce con turnos”».
- Las frases nunca muestran «left», «inner», «N:1». «¿Qué significa?» abre un panel con explicación y **ejemplo de 3 filas** que cambia según la opción marcada:

```
¿Qué significa «Conservar todas las filas de Ventas aunque no encuentren pareja»?

Ventas                    Turnos                     Resultado
 operación | importe       operación | canal          operación | importe | canal
 A1        | 100           A1        | Web            A1        | 100     | Web
 A2        | 200           A3        | Sucursal       A2        | 200     | (vacío)   <- sin pareja
 A3        | 300                                      A3        | 300     | Sucursal
(Datos inventados solo para explicar.)

Con «Conservar solo las filas que coinciden» el resultado tendría A1 y A3.
La fila A2 desaparecería del resultado; por eso conviene elegir cómo se informa («Avisar y seguir»).
```
  Cada pregunta tiene su ejemplo análogo (duplicados: dos filas de Turnos con A1; «frenar» vs «avisar»). Los ejemplos son texto estático ficticio, no usan datos de la receta.
- La política «Ignorar sin avisar» **no se ofrece**: el producto prohíbe silenciar registros (CLAUDE.md §3 criterio 3). Si el motor la incorpora, requiere ADR y copy específico.
- El texto de la pregunta se interpola con los nombres legibles de la entrada izquierda/derecha elegidos.
- Resumen en lenguaje natural debajo del paso, actualizado en vivo: «Por cada fila de Ventas de Cichero buscamos la fila de Turnos George con el mismo Nº Operación. Si no la encontramos, la fila se conserva y se informa en Inconsistencias. Si Turnos tiene el mismo Nº Operación repetido, se avisa y se sigue.»
- «Métricas por cruce»: casilla «Informar este cruce al operador en el resultado» (equivale a incluirlo en `summary.match_steps`), con el nombre del paso como etiqueta visible al operador. Se avisa: «El operador va a ver “{nombre del paso}: X emparejadas, Y sin coincidencia”. Usá un nombre que él entienda.»

### 7.4 Otros pasos (resumen de campos)
- **Apilar**: entradas ordenadas; casilla «Agregar una columna con el origen de cada fila» + nombre de columna. Verificación en vivo de columnas/tipos iguales con `message_es` («“Ventas Norte” tiene la columna “Zona” que “Ventas Sur” no tiene»). No hay opción de completar con vacíos.
- **Filtrar**: columna + condición (lista de operadores en lenguaje claro: «es igual a», «no es igual a», «es mayor que», «está vacía»…) + valor. Sin fórmulas libres.
- **Quitar duplicados**: columnas que definen «repetido» + qué fila conservar (política **sin defecto**: «la primera», «la última», «ninguna: frenar y avisar»…, según motor) + qué hacer con las descartadas (se informan en Inconsistencias).
- **Resumir**: agrupar por (columnas) + mediciones (Sumar / Contar / Promedio / Mínimo / Máximo) con nombre de la columna resultante. Importes: redondeo y decimales **a elegir** (sin defecto). `PENDIENTE_VALIDACIÓN_FUNCIONAL` política de redondeo.
- **Calcular**: nombre de columna nueva + operación entre columnas del catálogo permitido (sumar, restar, multiplicar, dividir, etc.); sin expresiones libres, sin fórmulas de Excel.

### 7.5 (ver §10 para publicación)

## 8. Paso 4 — Salidas

Acción primaria: «Siguiente».

```
Paso 4 de 5 · Salidas: ¿qué archivos va a descargar el operador?

Archivo de reporte final · nombre base: [ estadisticas-prestamos ]
  El nombre final lo arma PianoFlow con proceso, período (si se conoce) y fecha de ejecución.

Hojas del reporte                                        [ Agregar hoja ]
+- Hoja 1 · Nombre: [ Resumen ]      Datos de: [ Resumen por sucursal ▾ ]  [ ▲ ][ ▼ ][ Quitar ] -+
|  Columnas (en este orden)                                                                     |
|   1. Sucursal            Título en el reporte: [ Sucursal ]        [ ▲ ][ ▼ ][ Quitar ]       |
|   2. Canal               Título en el reporte: [ Canal ]           [ ▲ ][ ▼ ][ Quitar ]       |
|   3. Importe total       Título en el reporte: [ Importe total ]   [ ▲ ][ ▼ ][ Quitar ]       |
|   [ Agregar columna ▾ ]                                                                       |
|  Ordenar por: [ Sucursal ▾ ] [ de menor a mayor ▾ ]   [ Agregar otro orden ]                 |
|  Formato de importes: decimales [ 2 ▾ ]   (sin defecto: elegir)                               |
|  Etiqueta para celdas vacías *  ( ) Dejar la celda en blanco  ( ) Mostrar un texto: [ ____ ]  |
+-----------------------------------------------------------------------------------------------+
```

- «Datos de»: resultado de un paso o fuente (selector de nombres legibles).
- Reordenar columnas/hojas por botones ▲▼ (y opcional drag). Anuncio `aria-live` tras mover.
- **Etiqueta para vacíos**: pregunta explícita; con ejemplo: «Cuando una fila no tiene dato en esta columna (por ejemplo, un turno sin canal), ¿qué querés ver en el Excel?» Sin defecto. Advertencia: «Un vacío no significa “sin problema”: las filas sin coincidencia siempre se informan en “Inconsistencias”.»
- Hoja de **Inconsistencias**: el sistema la genera siempre; se muestra bloqueada («Se genera automáticamente: archivo, hoja, fila y motivo de cada registro a revisar. No se puede quitar.»).
- Límite de longitud de nombre de hoja (31, Excel) validado en vivo: «Excel no admite nombres de hoja de más de 31 caracteres.»
- Estado vacío: «Todavía no definiste ninguna hoja. Agregá al menos una para generar el reporte.»

En **Salidas**, cada columna de texto incorporada al reporte ofrece **Posprocesar celdas** (ADR-0019). Configura `outputs.sheets[].columns[].normalize` para esa columna y esa hoja; no modifica el cruce ni otras salidas. Las reglas inválidas bloquean Siguiente en Salidas, y **Ir al campo** abre el panel y enfoca el parámetro a completar. **Quitar posprocesamiento** elimina solo las reglas de esa columna.

## 9. Paso 5 — Revisar, probar y publicar

Acción primaria: **«Probar receta»** hasta que haya prueba exitosa del contenido actual; luego **«Publicar»**. (Una sola primaria visible por vez; la otra pasa a secundaria.)

### 9.1 Pantalla

```
Paso 5 de 5 · Revisar, probar y publicar

1. Resumen de la receta
   Nombre: Estadísticas de préstamos · Sector: Préstamos · Borrador v3
   Fuentes: Ventas de Cichero (demo) (varios archivos, hasta 20) · Turnos George (demo)
   Pasos:   1. Cruce con turnos — Ventas + Turnos
            2. Resumen por sucursal — Cruce con turnos
   Salida:  estadisticas-prestamos.xlsx (hojas: Resumen) + Inconsistencias
   [ Editar fuentes ] [ Editar combinaciones ] [ Editar salidas ]

2. Estado de validación
   ✔ La receta es válida.        (o)  ✖ 2 errores para corregir:
                                         · Paso 2 · «Resumen por sucursal» usa la columna “canal” que no existe en … [Ir al campo]
   Validación funcional con el sector: ⏳ Pendiente (la prueba técnica no la reemplaza)

3. Probá la receta como la va a usar el operador
   (zona de carga idéntica a la del operador, ver 9.2)
   [ Probar receta ]

4. Resultado de la prueba (de la versión actual)
   (ver 9.3)

[ Atrás ]  [ Guardar borrador ]                      [ Publicar ] (aria-disabled)
Motivo: Falta una prueba exitosa con esta versión. Si cambiás algo tendrás que volver a probar.
```

### 9.2 Zona de prueba
- Mismos componentes que el paso 2 del operador (`ux-flow.md` §3.3 y §10): una zona por fuente, validación al subir, misma ayuda del operador, entrada múltiple incluida. Etiqueta: «Prueba (no queda en el historial de los operadores)».
- «Probar receta» habilitado cuando todas las fuentes obligatorias están cargadas y la receta es válida; motivo en texto si no.
- Aviso de datos: «Usá archivos ficticios o aprobados para pruebas. No cargues datos reales sin autorización.» (política de CLAUDE.md §7).
- Procesamiento: igual que el operador (estado real del backend, sin porcentajes inventados; se puede salir y volver al borrador: la prueba sigue).

### 9.3 Resultado de la prueba
- Estado de la prueba (mismo vocabulario que el operador): «Prueba terminada», «Prueba terminada con observaciones», «La prueba falló».
- **Métricas por cruce**, una línea por cada cruce informado: «Cruce con turnos: 12 emparejadas, 2 sin coincidencia, 1 duplicada excluida (de 14 filas principales)». Se acompañan de las generales (recibidas, procesadas, emparejadas, sin coincidencia, duplicadas, observadas) y **«No disponible»** si el backend no informa una cifra. Los cruces no informados (`match_steps`) se listan como «No se informan al operador».
- **Vista previa automática** al terminar la prueba: tabla con los datos del reporte generado, selector entre reporte/inconsistencias, selector de hoja y páginas de 50 filas. Muestra encabezados, números de fila de Excel y formatos básicos de fechas, importes y porcentajes. La tabla permite desplazamiento vertical y horizontal con teclado.
- La vista previa lee el archivo de salida autorizado; no vuelve a ejecutar transformaciones. Diferencia estados de carga, hoja sin filas, error recuperable y resultado anterior a los últimos cambios. Si el procesamiento falla pero existe un archivo de inconsistencias, permite consultarlo en pantalla.
- Descargas de prueba opcionales debajo de la vista previa: reporte e inconsistencias.
- Texto fijo: «La prueba comprueba que la receta se ejecuta. No comprueba que el resultado coincida con el reporte aprobado: eso lo valida el sector.»
- «Prueba terminada con observaciones» **habilita** publicar (ADR: `succeeded_with_warnings` cuenta) pero se muestra aviso: «La prueba terminó con observaciones. Revisalas antes de publicar.»
- Si la definición cambió después de la prueba: el resultado se atenúa con la etiqueta «⚠ Prueba de una versión anterior de tus cambios. Volvé a probar.» (texto, no solo color).

### 9.4 Botón «Publicar»: condiciones y motivos
`aria-disabled`, enfocable, motivo en texto cercano (no solo tooltip). Se evalúa en este orden y se muestra el primer motivo:
1. Hay cambios sin guardar → «Guardá el borrador para poder publicar.»
2. Receta inválida → «Corregí los {n} errores de arriba para poder publicar.»
3. No hay prueba del contenido actual → «Falta una prueba exitosa con esta versión. Si cambiás algo tendrás que volver a probar.»
4. Última prueba falló → «La última prueba falló. Corregí y volvé a probar.»
5. Habilitado: «La prueba de esta versión está lista. Podés publicar.»

El frontend refleja el estado; el backend decide (`PUBLISH_REQUIREMENTS_NOT_MET` con `details`, ver §10).

### 9.5 Confirmación de publicar
«¿Publicar la versión v3 de “Estadísticas de préstamos”? Los operadores van a empezar a usar esta versión. La versión v2 pasará a “Retirada”. Una versión publicada no se puede editar: para cambiarla vas a crear una nueva versión. Recordá que la validación del sector sobre el resultado sigue pendiente.» [Publicar versión] [Cancelar]. Tras publicar: «✔ Versión v3 publicada. Los operadores ya pueden usarla.» [Ir al listado].

## 10. Copy de códigos nuevos (admin)

Todos se muestran con el texto del frontend mapeado por `code` (mismo contrato que el operador, `ux-flow.md` §5.1). Para errores de definición, el texto de cada ítem es el `message_es` del backend.

| Código | Dónde | Texto | Acción |
|---|---|---|---|
| RECIPE_ID_TAKEN | Paso 1, junto al identificador | «Ya existe un proceso con el identificador “{recipe_id}”. Elegí otro (por ejemplo, agregando el sector o el año).» | Campo en foco; sugerencia con sufijo |
| EDIT_CONFLICT | Al guardar | Diálogo: «Alguien más modificó este borrador mientras lo editabas ({autor} a las {hora}). Para no pisar su trabajo, no guardamos tus cambios.» Botones: **[Ver los cambios de la otra persona]** (recarga la última versión en panel de comparación) y **[Descargar mis cambios como copia]** (exporta JSON de lo que escribió); secundaria: [Seguir editando sin guardar] | No hay «Pisar» con un clic. Para quedarse con sus cambios debe recargar y reaplicar (ver §10.1). Se conservan los cambios locales en pantalla |
| DRAFT_EXISTS | Listado, «Crear nueva versión» | «“{nombre}” ya tiene un borrador (v{n}, de {autor}). Solo puede haber un borrador por proceso. Seguí con ese o descartalo para empezar de nuevo.» | [Ir al borrador] primaria; [Cancelar] |
| PUBLISH_REQUIREMENTS_NOT_MET | Paso 5, al intentar publicar (carrera) | «Todavía no se puede publicar: {motivo}.» donde `motivo` según `details`: sin prueba exitosa del contenido actual → «falta una prueba exitosa con la versión actual»; receta inválida → «la receta tiene errores»; prueba no realizada por un administrador del sector → «la prueba la tiene que hacer un administrador del sector». | Lleva a la zona de prueba o al primer error |
| TOO_MANY_FILES | Zona de carga (operador y prueba) | «Cargaste {count} archivos en «{source}» y el máximo es {max}. Quitá {exceso} para continuar.» | Lista de archivos con «Quitar» |
| RECIPE_INVALID | Resumen del paso 5 y junto a cada campo | Encabezado: «La receta tiene {n} errores. Corregilos para poder probarla.» y por cada ítem el `message_es` (ej. «El paso “Cruce con turnos” usa la columna “canal”, que no existe en “Ventas”»), con enlace «Ir al campo» según `path`. Sin `path` mapeable: se agrupa en «Otros». | Nunca muestra trazas ni códigos internos |
| RECIPE_VERSION_IMMUTABLE | Al intentar editar una versión publicada/retirada | «Esta versión ya está {publicada/retirada} y no se puede modificar. Creá una nueva versión para hacer cambios.» | [Crear nueva versión] |

### 10.1 Flujo de EDIT_CONFLICT
1. `PUT` devuelve 409 `EDIT_CONFLICT` (el `If-Match` no coincide).
2. Se abre el diálogo (foco al título, `role="alertdialog"`). Los cambios locales no se descartan.
3. «Ver los cambios de la otra persona»: panel de comparación en lenguaje claro por paso («Cambió en Fuentes: se agregó la columna “Canal”») si el backend envía la última definición; si no, solo «recargar».
4. El admin elige recargar (pierde sus cambios locales salvo que los haya descargado) o seguir editando sin guardar. Nunca se sobrescribe sin aceptación explícita y la nueva edición usa el nuevo `If-Match`.
5. Decisión de producto: no hay fusión automática en el MVP. Mitigación: aviso «María Pérez también tiene este borrador abierto» solo si el backend lo informa (opcional, fuera del contrato actual).

## 11. Estados, errores y accesibilidad

Estados del asistente: vacío (sin fuentes/pasos/hojas), cargando («Cargando receta…»), validando («Revisando…»), con cambios sin guardar, guardando («Guardando…», botón desactivado), guardado, guardado con errores de validación («Guardado. Todavía tiene {n} errores»), conflicto, probando, prueba terminada / con observaciones / fallida, publicable, publicando (botón desactivado, evita doble clic), publicada. Errores de red: `NETWORK_ERROR`/`SESSION_EXPIRED` (conservar lo escrito; tras reingresar, se restaura desde el borrador local de la sesión si el navegador lo permite, con aviso «Recuperamos tus cambios sin guardar»).

Accesibilidad (se suman a `ux-flow.md` §6):
- **Reordenar sin drag**: botones Subir/Bajar con `aria-label` descriptivo para pasos, columnas, hojas y archivos apilados; deshabilitar con `aria-disabled` en los extremos con el motivo. Drag-and-drop solo como mejora adicional.
- Tablas de columnas con `th scope`; en pantallas chicas, cada columna es una tarjeta con las mismas etiquetas.
- Cada radio de política tiene `fieldset`/`legend` con la pregunta completa y el «¿Qué significa?» es un botón que abre un diálogo (foco gestionado, Esc cierra, devuelve el foco).
- Diagrama de flujo con alternativa textual (lista numerada) y sin información solo por color/forma.
- Errores junto al campo con `aria-describedby`; resumen con enlaces; región `aria-live` para guardado, validación y resultado de prueba.
- Confirmaciones en `alertdialog`, foco inicial en el botón no destructivo, botón con verbo concreto.
- Foco visible ≥ 2 px, contraste 4.5:1, objetivos ≥ 44 px, sin límite de tiempo.

## 12. Plan de prueba de usabilidad (administradores)

Participantes: 4 a 6 analistas funcionales sin formación en programación. Datos ficticios. Sin instrucciones verbales.

| # | Tarea | Éxito si… |
|---|---|---|
| A1 | Crear una receta con 2 fuentes (ficticias) y un cruce, probarla y publicarla | Completa sin ayuda; publica solo tras prueba |
| A2 | Agregar una tercera fuente y un segundo cruce encadenado | Elige entradas correctas por nombre; entiende el diagrama |
| A3 | Explicar con sus palabras qué hace «Conservar todas las filas aunque no encuentren pareja» | Respuesta correcta tras leer ayuda/ejemplo |
| A4 | Configurar una fuente que acepta varios archivos | Marca la opción, fija máximo y entiende que se apilan |
| A5 | Cambiar algo después de probar y tratar de publicar | Entiende por qué no puede y vuelve a probar |
| A6 | Reordenar pasos solo con teclado | Lo logra sin trampas de foco |
| A7 | Resolver un `EDIT_CONFLICT` provocado | No pierde trabajo; explica qué pasó |
| A8 | Crear nueva versión de una publicada | No intenta editar la publicada; entiende que no afecta operadores hasta publicar |

Métricas: éxito sin ayuda A1 ≥ 80 %; comprensión de políticas (A3) 100 % de explicaciones correctas, cualquier elección «a ciegas» sin leer ayuda es hallazgo alto; errores de interacción ≤ 3 por tarea; 0 publicaciones sin prueba; tiempo de A1 medido; SEQ ≥ 5. Hallazgo crítico = el admin publica una política que no entiende o pierde cambios sin aviso.

## 13. Pendientes y supuestos abiertos para backend/producto

- ¿`PUT` acepta borradores inválidos/incompletos? (Este diseño lo asume; si no, el guardado explícito exige validez y se pierde el «guardar a medias».)
- `message_es` y `path`: acordar formato de `path` (ej. `inputs[0].columns[2].type`) y que el texto referencie nombres legibles (labels), no ids.
- ¿El backend informa quién editó el borrador y cuándo en `EDIT_CONFLICT`? (necesario para el texto del diálogo.) Y si devuelve la última definición para comparar.
- Lista exacta de políticas admitidas para `on_unmatched`, `on_duplicate_key` y `deduplicate`: el asistente muestra solo las del motor; ninguna silencia registros. `PENDIENTE_VALIDACIÓN_FUNCIONAL`.
- Importar títulos desde un Excel de ejemplo: ¿entra en el MVP? (no afecta contrato).
- Método para que `Probar` sobre una versión publicada (listado) sea de solo lectura o abra una copia: propuesta, ejecutar como prueba sin habilitar publicación.
- Textos de ayuda reales de cada fuente: los define el sector.
