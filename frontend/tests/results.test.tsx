import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { pollConfig } from '../src/features/executions/usePolling';
import { ME, jsonResponse, makeExecution, mockApi, renderApp } from './helpers';

const UNMATCHED = { code: 'UNMATCHED_ROWS', severity: 'warning' as const, input_id: 'ventas', step_id: 'relacion', column: 'operacion_id', row_ref: 7, count: 12, params: { side: 'left' } };

function route(ex: ReturnType<typeof makeExecution>, extra: Record<string, () => Response> = {}) {
  return mockApi({ 'GET /me': () => jsonResponse(ME), 'GET /executions/ex1': () => jsonResponse(ex), ...extra });
}

beforeEach(() => { pollConfig.initialMs = 5; pollConfig.maxMs = 10; });
afterEach(() => vi.unstubAllGlobals());

describe('Resultados', () => {
  it('terminado con observaciones: estado distinto de «Terminado», advertencias y acción destacada de inconsistencias', async () => {
    route(makeExecution('succeeded_with_warnings', { issues: [UNMATCHED] }));
    renderApp('/ejecuciones/ex1');
    const title = await screen.findByTestId('result-title');
    expect(title).toHaveAttribute('data-status', 'succeeded_with_warnings');
    expect(title).toHaveTextContent('Terminado con observaciones');
    expect(title).not.toHaveTextContent('sin observaciones');
    expect(title).toHaveFocus();
    expect(screen.getByTestId('warn-note')).toHaveTextContent('Un registro sin coincidencia no significa que esté bien');
    expect(screen.getByTestId('result-issues')).toHaveTextContent('Se encontraron 12 registros sin coincidencia');
    expect(screen.getByTestId('result-issues')).toHaveTextContent('Descargá «Inconsistencias»');
    expect(screen.getByTestId('metric-unmatched')).toHaveTextContent('12 filas');
    expect(screen.getByTestId('download-issues')).toHaveClass('primary');
    expect(screen.getByTestId('download-report')).not.toHaveClass('primary');
    expect(screen.getByRole('button', { name: 'Ejecutar nuevamente' })).toBeInTheDocument();
  });

  it('terminado sin observaciones: tilde y reporte final como acción principal', async () => {
    route(makeExecution('succeeded', { summary: { processed: 5, matched: 5, unmatched: 0, duplicates: 0, excluded: 0 } }));
    renderApp('/ejecuciones/ex1');
    const title = await screen.findByTestId('result-title');
    expect(title).toHaveTextContent('Terminado — reporte completo, sin observaciones');
    expect(screen.getByTestId('download-report')).toHaveClass('primary');
    expect(screen.getByTestId('metric-unmatched')).toHaveTextContent('0 filas');
  });

  it('métricas faltantes muestran «No disponible», nunca 0', async () => {
    route(makeExecution('succeeded_with_warnings', { summary: null }));
    renderApp('/ejecuciones/ex1');
    await screen.findByTestId('result-title');
    for (const k of ['processed', 'matched', 'unmatched', 'duplicates']) {
      expect(screen.getByTestId(`metric-${k}`)).toHaveTextContent('No disponible');
    }
  });

  it('fallida: sin reporte final, con reintento y código de soporte', async () => {
    route(makeExecution('failed', { summary: null, artifacts: [], issues: [{ code: 'JOB_FAILED', severity: 'blocking', input_id: null, step_id: null, column: null, row_ref: null, count: null, params: { support_ref: 'SR-42' } }] }));
    renderApp('/ejecuciones/ex1');
    const title = await screen.findByTestId('result-title');
    expect(title).toHaveTextContent('No se pudo completar');
    expect(screen.getByTestId('result-card')).toHaveTextContent('SR-42');
    expect(screen.queryByTestId('download-report')).not.toBeInTheDocument();
    expect(screen.getByTestId('retry-button')).toBeInTheDocument();
    expect(screen.getByTestId('reload-files-button')).toBeInTheDocument();
  });

  it('vencida: sin descargas y con «Ejecutar nuevamente»', async () => {
    route(makeExecution('expired', { artifacts: [], expires_at: '2026-12-07T10:07:36-03:00' }));
    renderApp('/ejecuciones/ex1');
    expect(await screen.findByTestId('result-title')).toHaveTextContent('venció');
    expect(screen.getByTestId('result-card')).toHaveTextContent('07/12/2026');
    expect(screen.queryByTestId('download-issues')).not.toBeInTheDocument();
    expect(screen.getByTestId('rerun-button')).toBeInTheDocument();
  });

  it('descarga con error muestra mensaje accionable', async () => {
    route(makeExecution('succeeded_with_warnings', { issues: [UNMATCHED] }), {
      'GET /executions/ex1/artifacts/a-issues': () => jsonResponse({ error: { code: 'EXECUTION_EXPIRED' } }, 410),
    });
    renderApp('/ejecuciones/ex1');
    await userEvent.click(await screen.findByTestId('download-issues'));
    expect(await screen.findByTestId('download-error')).toHaveTextContent('Esta ejecución venció');
  });
});

describe('Procesamiento (polling)', () => {
  it('muestra estado real y pasa al resultado al terminar, sin porcentajes', async () => {
    pollConfig.initialMs = 60; pollConfig.maxMs = 60;
    const states = [makeExecution('queued'), makeExecution('running'), makeExecution('running'), makeExecution('succeeded')];
    let i = 0;
    mockApi({ 'GET /me': () => jsonResponse(ME), 'GET /executions/ex1': () => jsonResponse(states[Math.min(i++, states.length - 1)]) });
    renderApp('/ejecuciones/ex1');
    expect(await screen.findByTestId('processing-status')).toHaveTextContent('En espera de turno');
    expect(screen.queryByText(/%/)).not.toBeInTheDocument();
    await waitFor(() => expect(screen.getByTestId('processing-status')).toHaveTextContent('Procesando archivos…'));
    expect(screen.getByRole('link', { name: 'Volver al historial' })).toBeInTheDocument();
    expect(await screen.findByTestId('result-title')).toHaveAttribute('data-status', 'succeeded');
    const callsAtEnd = vi.mocked(fetch).mock.calls.length;
    await new Promise((r) => setTimeout(r, 60));
    expect(vi.mocked(fetch).mock.calls.length).toBe(callsAtEnd); // deja de consultar
  });

  it('tolera un corte de red y sigue consultando', async () => {
    let n = 0;
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      if (url.endsWith('/me')) return jsonResponse(ME);
      n += 1;
      if (n === 1) return jsonResponse(makeExecution('running'));
      if (n === 2) throw new TypeError('x');
      return jsonResponse(makeExecution('succeeded'));
    }));
    renderApp('/ejecuciones/ex1');
    expect(await screen.findByTestId('result-title')).toHaveAttribute('data-status', 'succeeded');
  });
});

describe('Historial', () => {
  const item = (id: string, status: string) => ({
    execution_id: id, recipe_id: 'demo_prestamos', recipe_version: 1, display_name: 'Estadísticas de préstamos (demo)', status,
    requested_by: { user_id: 'u1', display_name: 'Operadora Demo' }, created_at: '2026-11-28T10:15:00-03:00', finished_at: null, period: null, can_download: status.startsWith('succeeded'),
  });

  it('lista con estado en texto, usuario «Vos» y filtro por estado', async () => {
    const m = mockApi({
      'GET /me': () => jsonResponse(ME),
      'GET /executions': ({ url }) => jsonResponse({ items: url.includes('status=failed') ? [item('e3', 'failed')] : [item('e1', 'succeeded_with_warnings'), item('e2', 'expired')], next_cursor: null }),
    });
    renderApp('/historial');
    const table = await screen.findByTestId('history-table');
    await waitFor(() => expect(table).toHaveTextContent('Vos'));
    expect(table).toHaveTextContent('Terminado con observaciones');
    expect(table).toHaveTextContent('Vencido');
    expect(table).toHaveTextContent('28/11/2026 10:15');
    await userEvent.selectOptions(screen.getByLabelText('Estado'), 'failed');
    await waitFor(() => expect(screen.getByTestId('history-table')).toHaveTextContent('Con error'));
    expect(m.calls.some((c) => c.path.includes('status=failed'))).toBe(true);
  });

  it('estado vacío con acción', async () => {
    mockApi({ 'GET /me': () => jsonResponse(ME), 'GET /executions': () => jsonResponse({ items: [], next_cursor: null }) });
    renderApp('/historial');
    expect(await screen.findByTestId('history-empty')).toHaveTextContent('Todavía no hiciste ninguna ejecución');
    expect(screen.getByRole('link', { name: 'Ir a Procesos' })).toBeInTheDocument();
  });
});
