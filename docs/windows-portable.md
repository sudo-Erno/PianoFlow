# PianoFlow portable para Windows

El paquete `dist/PianoFlow-Windows-x64.zip` está pensado para Windows 10/11 de
64 bits con procesador Intel/AMD. El destinatario extrae todo el ZIP y abre
`PianoFlow.exe` con doble clic. La interfaz se abre en su navegador habitual.
No necesita instalar Python, Excel, Node, Redis, PostgreSQL ni Docker, ni tener
Internet para usar el programa.

La ventana del lanzador permite reabrir el navegador y cerrar PianoFlow.
Antes de cerrar conviene esperar a que finalicen las ejecuciones. El cierre
normal espera los trabajos activos; si el lanzador termina abruptamente,
Windows termina también el proceso hijo mediante un Job Object. Una segunda
apertura del EXE recupera la ventana existente en esa sesión de Windows.

## Datos y alcance

Esta edición conserva la POC actual: usuarios ficticios (`op_demo`), SQLite y
trabajos en hilos. Se mantiene el aviso de desarrollo en la interfaz. Incluye
las recetas de `recipes/examples` y una selección explícita de Excel sintéticos
válidos en `Ejemplos`. No se incluyen bases existentes, datos del usuario,
secretos, archivos `.env` ni resultados de ejecuciones anteriores.

Cada PC guarda su base, recetas creadas, historial y archivos en
`%LOCALAPPDATA%\PianoFlow`. Mover o reemplazar la carpeta del programa no borra
esos datos. Se conserva la retención de cargas de 24 horas y de resultados de
7 días. Los Excel descargados se conservan en la ubicación que elija el usuario.
No hay sincronización ni servidor compartido entre destinatarios.

El motor escucha únicamente en `127.0.0.1`, en un puerto libre asignado por el
sistema. Rechaza otros encabezados Host y solicitudes con un Origin distinto.
No modifica la configuración de los despliegues web existentes. No implementa
el SSO corporativo pendiente en el proyecto.

## Volver a generar el ZIP

En una computadora de desarrollo con Python 3.12+, Node/npm e Internet:

```bash
python3 desktop/build_windows.py
```

En Windows, usar `python` en lugar de `python3`. Si se desea reinstalar exactamente
las dependencias del frontend, ejecutar antes `npm ci` en `frontend`.
El script compila el frontend en una carpeta separada, incorpora la distribución
embebible oficial de Python y descarga las ruedas Windows fijadas en
`backend/uv.lock`, comprobando sus SHA-256. Selecciona el grafo de dependencias
del modo local; no incorpora los extras de servidor. `DEPENDENCIAS.json`
identifica los paquetes y sus hashes, y se conservan sus metadatos/licencias.

El pequeño lanzador nativo se compila con Zig 0.14.1, descargado y verificado
contra el manifiesto oficial. Puede reutilizarse un compilador con `--zig /ruta/zig`.
La caché y los archivos intermedios quedan en `.build`, fuera del paquete.
El ZIP y su archivo SHA-256 quedan en `dist`.

La distribución embebible está documentada en
[Python para Windows](https://docs.python.org/3.12/using/windows.html#the-embeddable-package).

## Verificación

Prueba de integración del EXE en Windows, tras extraer el ZIP:

```powershell
python desktop/smoke_test.py --package "C:\Prueba PianoFlow\PianoFlow" --data-dir "$env:TEMP\Prueba datos PianoFlow"
```

La prueba inicia el EXE, espera la disponibilidad real de la API, abre rutas de
la interfaz, valida identidad y catálogo, carga dos XLSX sintéticos, procesa una
receta, descarga y verifica los XLSX, cierra el programa y comprueba la
persistencia tras volver a abrirlo. Usar una carpeta de datos exclusiva de prueba.
La opción `--external` permite probar una instancia ya abierta bajo Wine.

El workflow `Windows portable` permite generar y probar el ZIP en un runner
Windows mediante ejecución manual o un tag `windows-v*`. Sus artefactos contienen
el ZIP y el checksum. Que exista el workflow no significa que se haya ejecutado.

Validación realizada el 3 de diciembre de 2026: ZIP final extraído en una ruta
con espacios y tildes, ejecutable y Python de Windows ejecutados con Wine 9,
prueba completa de procesamiento/descarga y persistencia tras reinicio aprobada.
Además, 348 tests de backend aprobados; el test que requiere PostgreSQL se omitió
por no estar configurado ese servicio de prueba. Lint y compilación TypeScript/Vite
aprobados. No se hizo una prueba en una instalación real de Windows ni se ejecutó
el workflow remoto. El ZIP generado mide 67,7 MiB.

## Entrega

Enviar el ZIP completo, no solamente el EXE. El runtime de procesamiento de
Excel puede hacer que el ZIP exceda el límite de adjuntos del correo; en ese
caso enviar un enlace de descarga al ZIP. El paquete no tiene firma digital:
Windows, el antivirus o las políticas de correo de la organización pueden
requerir validación de Sistemas. Para soporte, revisar
`%LOCALAPPDATA%\PianoFlow\pianoflow.log`.
