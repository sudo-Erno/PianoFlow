import { fireEvent, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { clearDraft } from '../src/lib/drafts';
import { ME, RECIPE, type Handler, jsonResponse, makeExecution, makeUpload, mockApi, renderApp, xlsx } from './helpers';

const MISSING_COL = {
  code: 'MISSING_COLUMNS', severity: 'blocking' as const, input_id: 'turnos', step_id: null, column: null, row_ref: null, count: 1,
  params: { columns: ['canal'] },
};

function baseRoutes(extra: Record<string, Handler> = {}) {
  return {
    'GET /me': () => jsonResponse(ME),
    'GET /recipes/demo_prestamos': () => jsonResponse(RECIPE),
    ...extra,
  };
}

beforeEach(() => clearDraft('demo_prestamos'));
afterEach(() => vi.unstubAllGlobals());

async function upload(inputId: string, name: string) {
  await userEvent.upload(await screen.findByTestId(`file-input-${inputId}`), xlsx(name));
}

describe('Carga de archivos', () => {
  it('archivo válido: marca cargado, muestra filas y habilita Continuar', async () => {
    mockApi(baseRoutes({
      'POST /uploads': async () => jsonResponse(makeUpload('ventas', 'valid'), 201),
    }));
    renderApp('/procesos/demo_prestamos');
    expect(await screen.findByRole('heading', { name: 'Cargar archivos' })).toBeInTheDocument();
    expect(screen.getByTestId('step-label')).toHaveTextContent('Paso 2 de 4');
    expect(screen.getByTestId('continue-button')).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByTestId('continue-reason')).toHaveTextContent('Falta cargar: Ventas (archivo de ejemplo), Turnos (archivo de ejemplo).');
    await upload('ventas', 'ventas_demo.xlsx');
    await waitFor(() => expect(screen.getByTestId('state-ventas')).toHaveTextContent('Cargado'));
    expect(screen.getByTestId('file-ventas')).toHaveTextContent('ventas_demo.xlsx');
    expect(screen.getByTestId('file-ventas')).toHaveTextContent('120');
    expect(screen.getByTestId('continue-reason')).toHaveTextContent('Falta cargar: Turnos (archivo de ejemplo).');
  });

  it('archivo inválido: mensaje con archivo, hoja y qué hacer; el otro archivo no se pierde', async () => {
    mockApi(baseRoutes({
      'POST /uploads': ({ init }) => {
        const id = (init.body as FormData).get('input_id');
        return jsonResponse(id === 'ventas' ? makeUpload('ventas', 'valid') : makeUpload('turnos', 'invalid', [MISSING_COL], 'turnos_nov.xlsx'), 201);
      },
    }));
    renderApp('/procesos/demo_prestamos');
    await upload('ventas', 'ventas_demo.xlsx');
    await waitFor(() => expect(screen.getByTestId('state-ventas')).toHaveTextContent('Cargado'));
    await upload('turnos', 'turnos_nov.xlsx');
    const issues = await screen.findByTestId('issues-turnos');
    expect(issues).toHaveTextContent('Falta la columna “canal” de la hoja “Turnos” del archivo “turnos_nov.xlsx”. Revisá que hayas elegido la exportación correcta.');
    expect(screen.getByTestId('state-turnos')).toHaveTextContent('Con errores');
    expect(screen.getByTestId('error-summary')).toBeInTheDocument();
    expect(screen.getByTestId('file-ventas')).toBeInTheDocument(); // se conserva
    expect(screen.getByTestId('continue-button')).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByTestId('continue-reason')).toHaveTextContent('Hay archivos para reemplazar');
  });

  it('error de red al subir: texto accionable por origen y conserva los demás', async () => {
    let n = 0;
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith('/me')) return jsonResponse(ME);
      if (url.includes('/recipes/')) return jsonResponse(RECIPE);
      if (init?.method === 'POST') { n += 1; if (n === 1) return jsonResponse(makeUpload('ventas', 'valid'), 201); throw new TypeError('x'); }
      return jsonResponse({}, 404);
    }));
    renderApp('/procesos/demo_prestamos');
    await upload('ventas', 'v.xlsx');
    await waitFor(() => expect(screen.getByTestId('state-ventas')).toHaveTextContent('Cargado'));
    await upload('turnos', 't.xlsx');
    expect(await screen.findByTestId('error-turnos')).toHaveTextContent('No se pudo subir “t.xlsx”');
    expect(screen.getByTestId('file-ventas')).toBeInTheDocument();
  });

  it('reemplazar un archivo válido pide confirmación', async () => {
    mockApi(baseRoutes({ 'POST /uploads': () => jsonResponse(makeUpload('ventas', 'valid'), 201) }));
    renderApp('/procesos/demo_prestamos');
    await upload('ventas', 'v.xlsx');
    await waitFor(() => expect(screen.getByTestId('pick-ventas')).toHaveTextContent('Reemplazar archivo'));
    await userEvent.click(screen.getByTestId('pick-ventas'));
    expect(screen.getByRole('alertdialog')).toHaveTextContent('¿Reemplazar “ventas_demo.xlsx”');
    expect(screen.getByTestId('confirm-no')).toHaveFocus();
    await userEvent.keyboard('{Escape}');
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
  });
});

describe('Revisar y procesar', () => {
  async function toReview(postExecution: Handler) {
    const m = mockApi(baseRoutes({
      'POST /uploads': ({ init }) => {
        const id = (init.body as FormData).get('input_id') as string;
        return jsonResponse(makeUpload(id, id === 'turnos' ? 'valid_with_warnings' : 'valid'), 201);
      },
      'POST /executions': postExecution,
      'GET /executions/ex1': () => jsonResponse(makeExecution('running')),
    }));
    renderApp('/procesos/demo_prestamos');
    await upload('ventas', 'v.xlsx');
    await waitFor(() => expect(screen.getByTestId('state-ventas')).toHaveTextContent('Cargado'));
    await upload('turnos', 't.xlsx');
    await waitFor(() => expect(screen.getByTestId('state-turnos')).toHaveTextContent('advertencias'));
    await userEvent.click(screen.getByTestId('continue-button'));
    await screen.findByRole('heading', { name: 'Revisar y procesar' });
    return m;
  }

  it('doble clic envía una sola ejecución con una idempotency_key', async () => {
    let release!: () => void;
    const gate = new Promise<void>((r) => { release = r; });
    const m = await toReview(async () => { await gate; return jsonResponse({ execution_id: 'ex1', status: 'queued', created_at: '' }, 202); });
    expect(screen.getByTestId('review-summary')).toHaveTextContent('0 bloqueos · 1 advertencia · 1 archivo correcto');
    const btn = screen.getByTestId('process-button');
    fireEvent.click(btn);
    fireEvent.click(btn);
    fireEvent.click(btn);
    expect(btn).toHaveTextContent('Procesando…');
    expect(btn).toHaveAttribute('aria-disabled', 'true');
    release();
    await screen.findByTestId('processing-view');
    const posts = m.calls.filter((c) => c.method === 'POST' && c.path === '/executions');
    expect(posts).toHaveLength(1);
    const body = JSON.parse(posts[0]?.init.body as string) as { idempotency_key: string; uploads: Record<string, string> };
    expect(body.idempotency_key).toMatch(/^[0-9a-f-]{36}$/);
    expect(body.uploads).toEqual({ ventas: 'up-ventas', turnos: 'up-turnos' });
    expect(screen.getByRole('link', { name: 'Volver al historial' })).toBeInTheDocument();
  });

  it('si el servidor rechaza un archivo vencido vuelve al paso 2 y conserva el otro', async () => {
    await toReview(() => jsonResponse({ error: { code: 'UPLOAD_EXPIRED', details: [{ field: 'uploads.turnos', code: 'UPLOAD_EXPIRED' }] } }, 410));
    await userEvent.click(screen.getByTestId('process-button'));
    expect(await screen.findByTestId('error-turnos')).toHaveTextContent('venció');
    expect(screen.getByTestId('file-ventas')).toBeInTheDocument();
    expect(screen.queryByTestId('file-turnos')).not.toBeInTheDocument();
  });
});
