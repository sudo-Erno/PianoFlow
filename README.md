# Equipo de subagentes Claude Code — PianoFlow

Para generar y distribuir la aplicación como un ZIP con `PianoFlow.exe`, ver
[PianoFlow portable para Windows](docs/windows-portable.md).

## Guía de uso de PianoFlow

Para aprender a usar la aplicación desde cero, consultá la [Guía de uso para el operador](docs/guia-operador.md): acceso, preparación y carga de Excel, procesamiento, revisión de inconsistencias, descargas e historial. Incluye el caso de Estadísticas diarias de Consumo y prácticas con archivos ficticios.

Este paquete instala **8 subagentes especializados** para un proyecto de Banco Piano. Compatible con el formato de subagentes de Claude Code: un archivo Markdown por agente, con frontmatter YAML.

## Instalación
Desde la raíz del repositorio PianoFlow:

```bash
unzip PianoFlow_Claude_Agents.zip -d .
claude
```

El ZIP contiene `CLAUDE.md` y `.claude/agents/`. **Si ya existe un `CLAUDE.md` con cambios propios, no lo sobrescribas:** copiá solo `.claude/agents/`. Puede ser necesario reiniciar Claude Code si no aparece un agente.

## Equipo
| Agente | Enfoque | Permiso previsto |
|---|---|---|
| `producto-ux` | UX, copy, flujos, accesibilidad | especificaciones |
| `arquitectura` | contratos, módulos y ADR | documentación |
| `motor-recetas` | Python/Polars, joins, validaciones | implementación del motor |
| `backend-api` | FastAPI, persistencia, ejecuciones | implementación backend |
| `frontend-operador` | React/TypeScript, wizard operador | implementación frontend |
| `seguridad-compliance` | revisión de seguridad bancaria | **solo lectura** |
| `qa-validacion` | fixtures y tests | implementación de tests |
| `devops-despliegue` | contenedores, CI y entorno POC | infraestructura de desarrollo |

## Reglas para coordinar sin conflictos
El **Claude principal actúa como coordinador**: decide objetivos y delega. Los subagentes se especializan; no todos tienen que ejecutarse en paralelo. Mantener único responsable por módulo y contratos claros entre equipos.

Orden recomendado: `producto-ux` + `arquitectura` → `motor-recetas` → `backend-api` + `frontend-operador` → `qa-validacion` + `seguridad-compliance` → `devops-despliegue`.

Aprobación humana de cambios que afecten reglas de negocio, seguridad o datos reales. Nunca alimentar la POC con datos bancarios reales sin controles autorizados.

## Cómo invocarlos
En Claude Code:

> Usá el agente producto-ux para diseñar el flujo de ejecución de recetas para operadores.
>
> Usá el agente arquitectura para definir contratos API/recetas antes de escribir código.
>
> Delegá al agente motor-recetas una implementación incremental del primer caso con fixtures sintéticos.
>
> Pedile al agente seguridad-compliance revisar el diseño en modo solo lectura.

Claude Code también puede delegarlos automáticamente cuando el pedido coincide con sus descripciones.

## Primer prompt recomendado
> Leé CLAUDE.md. Actuá como coordinador técnico de PianoFlow. Primero pedí a `producto-ux` que proponga el recorrido de operador de 4 pasos y a `arquitectura` que defina límites y contratos mínimos. Integrá sus resultados en un plan de hitos. No inventes columnas ni reglas reales de Cichero y George: usá datos sintéticos. Antes de implementar, presentá los criterios de aceptación. Luego implementá un vertical slice: seleccionar receta → cargar dos XLSX → validar → ejecutar join seguro → descargar Excel y archivo de inconsistencias. Delegá módulo por módulo y ejecutá los tests al finalizar.
