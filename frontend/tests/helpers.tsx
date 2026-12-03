import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { vi } from 'vitest';
import { App } from '../src/App';
import type { Execution, Me, RecipeDetail, RecipeListItem, Upload } from '../src/api/types';

export const ME: Me = {
  user_id: 'u1', username: 'op_demo', display_name: 'Operadora Demo', role: 'operator',
  sector: { code: 'demo_comercial', name: 'Comercial (demo)' }, permissions: ['recipes:read', 'executions:create', 'executions:read_own', 'recipes:admin'], environment: 'development', dev_auth: true,
};

export const RECIPE_ITEM: RecipeListItem = {
  recipe_id: 'demo_prestamos', version: 1, display_name: 'Estadísticas de préstamos (demo)',
  description: 'Cruza ventas con turnos y resume importes. Usa datos ficticios.',
  sector: ME.sector, functional_validation_status: 'pending', input_count: 2,
  last_execution: { execution_id: 'e0', status: 'succeeded_with_warnings', finished_at: '2026-11-30T09:42:10-03:00' },
};
export const RECIPE_ITEM_2: RecipeListItem = {
  ...RECIPE_ITEM, recipe_id: 'demo_referidos', display_name: 'Referidos (demo)', description: 'Cruza altas con referidos.', last_execution: null,
};

const input = (id: string, label: string) => ({
  input_id: id, label, help: `Exportación de ${id}.`, required: true, formats: ['xlsx'],
  accept: '.xlsx', max_size_bytes: 20971520, sheet_hint: label.split(' ')[0] ?? null, header_row: 1,
});
export const RECIPE: RecipeDetail = {
  recipe_id: 'demo_prestamos', version: 1, display_name: 'Estadísticas de préstamos (demo)',
  description: 'x', sector: ME.sector,
  inputs: [input('ventas', 'Ventas (archivo de ejemplo)'), input('turnos', 'Turnos (archivo de ejemplo)')],
};

export function makeUpload(inputId: string, status: Upload['validation']['status'], issues: Upload['validation']['issues'] = [], name = `${inputId}_demo.xlsx`): Upload {
  return {
    upload_id: `up-${inputId}`, recipe_id: 'demo_prestamos', recipe_version: 1, input_id: inputId,
    original_filename: name, size_bytes: 100, sha256: 'x', created_at: '', expires_at: '',
    validation: { input_id: inputId, status, sheet_name: inputId === 'ventas' ? 'Ventas' : 'Turnos', row_count: 120, period: null, issues },
  };
}

export function makeExecution(status: Execution['status'], over: Partial<Execution> = {}): Execution {
  return {
    execution_id: 'ex1', recipe: { recipe_id: 'demo_prestamos', version: 1, display_name: RECIPE.display_name },
    status, requested_by: { user_id: 'u1', display_name: 'Operadora Demo' }, sector: ME.sector,
    created_at: '2026-11-30T10:07:30-03:00', started_at: null, finished_at: '2026-11-30T10:07:36-03:00', expires_at: null,
    period: null,
    inputs: [{ input_id: 'ventas', label: 'Ventas (archivo de ejemplo)', upload_id: 'up-ventas', original_filename: 'ventas_demo.xlsx', size_bytes: 1, row_count: 120 }],
    summary: { processed: 120, matched: 108, unmatched: 12, duplicates: 0, excluded: 0 },
    issues: [], artifacts: [
      { artifact_id: 'a-report', kind: 'report', filename: 'r.xlsx', media_type: 'x', size_bytes: 1 },
      { artifact_id: 'a-issues', kind: 'issues', filename: 'i.xlsx', media_type: 'x', size_bytes: 1 },
    ],
    ...over,
  };
}

export function jsonResponse(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json', ...headers } });
}

export type Handler = (req: { url: string; method: string; init: RequestInit }) => Response | Promise<Response>;

/** Mock de fetch: rutas "METODO /ruta-sin-/api/v1". Las más específicas primero. */
export function mockApi(routes: Record<string, Handler>) {
  const calls: { method: string; path: string; init: RequestInit }[] = [];
  const fn = vi.fn(async (url: string, init: RequestInit = {}) => {
    const method = (init.method ?? 'GET').toUpperCase();
    const path = url.replace('/api/v1', '');
    calls.push({ method, path, init });
    for (const [key, h] of Object.entries(routes)) {
      const [m, p] = key.split(' ') as [string, string];
      if (m === method && (path === p || path.startsWith(`${p}?`))) return h({ url: path, method, init });
    }
    return jsonResponse({ error: { code: 'BAD_REQUEST' } }, 400);
  });
  vi.stubGlobal('fetch', fn);
  return { calls, fn };
}

export function renderApp(path = '/') {
  return render(
    <MemoryRouter initialEntries={[path]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <App />
    </MemoryRouter>,
  );
}

export const xlsx = (name: string) => new File(['x'], name, { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' });
