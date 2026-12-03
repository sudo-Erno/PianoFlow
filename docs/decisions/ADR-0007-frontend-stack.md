# ADR-0007 — Frontend: Vite 5 + React 18 + TypeScript, CSS propio con tokens

- Estado: Aceptada (2026-11-30)

## Decisión
- Vite 5, React 18, TypeScript estricto, Node 18 (compatible con Vite 5).
- Sin librería de componentes ni framework CSS en la POC: CSS propio con tokens (variables CSS de color, espaciado, tipografía, foco) en `frontend/src/styles/`. Componentes accesibles propios (botón, zona de carga, alerta, stepper) con roles ARIA y foco visible.
- Cliente HTTP tipado en `frontend/src/api/` escrito a mano a partir de `docs/api-contract.md` (sin generador en la POC).
- Copy de issues/errores: mapa `IssueCode → texto` en el frontend, definido por producto-ux en `docs/ux-flow.md`; códigos desconocidos → texto genérico.
- Pruebas: Vitest + Testing Library (unidad/componentes), Playwright (E2E contra backend con `thread` + SQLite + fixtures sintéticos).
- Router: el mínimo necesario (React Router) — dependencia a justificar por frontend-operador si se agrega.

## Alternativas
- Librería de UI (MUI, Chakra, etc.): acelera, pero agrega peso y requiere aprobación; CLAUDE.md pide «librería aprobada», que aún no existe.
- Next.js: SSR innecesario para una app interna detrás de la API.

## Consecuencias
- Más trabajo inicial de accesibilidad en componentes propios; control total del diseño.
- Node 18 está fuera de soporte upstream: actualizar a una LTS vigente cuando Sistemas lo habilite (riesgo registrado).

## Rollback
Los tokens CSS permiten adoptar una librería aprobada más adelante sin cambiar la API.
