import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { RecipeDetail, Upload } from '../src/api/types';
import { clearDraft } from '../src/lib/drafts';
import { pollConfig } from '../src/features/executions/usePolling';
import { ME, RECIPE, jsonResponse, makeExecution, mockApi, renderApp, xlsx } from './helpers';

const MULTI: RecipeDetail = {
  ...RECIPE,
  inputs: [{ ...RECIPE.inputs[0]!, multiple: { max_files: 3 } }, RECIPE.inputs[1]!],
};

const BLOCK = {
  code: 'MISSING_COLUMNS', severity: 'blocking' as const, input_id: 'ventas', step_id: null, column: null, row_ref: null, count: 1,
  params: { columns: ['importe'] },
};

function uploadFor(form: FormData): Upload {
  const file = form.get('file') as File;
  const id = form.get('input_id') as string;
  const bad = file.name.includes('malo');
  return {
    upload_id: `up-${file.name}`, recipe_id: 'demo_prestamos', recipe_version: 1, input_id: id, original_filename: file.name,
    size_bytes: 1, sha256: 'x', created_at: '', expires_at: '',
    validation: { input_id: id, status: bad ? 'invalid' : 'valid', sheet_name: 'Ventas', row_count: 100, period: null, issues: bad ? [BLOCK] : [] },
  };
}

function setup(extra: Record<string, () => Response> = {}) {
  return mockApi({
    'GET /me': () => jsonResponse(ME),
    'GET /recipes/demo_prestamos': () => jsonResponse(MULTI),
    'POST /uploads': ({ init }) => jsonResponse(uploadFor(init.body as FormData), 201),
    ...extra,
  });
}

beforeEach(() => { clearDraft('demo_prestamos'); pollConfig.initialMs = 5; pollConfig.maxMs = 10; });
afterEach(() => vi.unstubAllGlobals());

describe('Fuente con varios archivos', () => {
  it('lista numerada en orden de carga, reordenar y enviar ids en orden', async () => {
    const m = setup({ 'POST /executions': () => jsonResponse({ execution_id: 'ex1', status: 'queued', created_at: '' }, 202), 'GET /executions/ex1': () => jsonResponse(makeExecution('running')) });
    renderApp('/procesos/demo_prestamos');
    const input = await screen.findByTestId('file-input-ventas');
    await userEvent.upload(input, [xlsx('norte.xlsx'), xlsx('sur.xlsx')]);
    const list = await screen.findByTestId('list-ventas');
    await waitFor(() => expect(within(list).getAllByRole('listitem')).toHaveLength(2));
    await waitFor(() => expect(screen.getByTestId('item-state-ventas-2')).toHaveTextContent('Correcto'));
    expect(screen.getByTestId('item-ventas-1')).toHaveTextContent('norte.xlsx');
    expect(screen.getByTestId('item-ventas-2')).toHaveTextContent('sur.xlsx');
    expect(screen.getByTestId('state-ventas')).toHaveTextContent('2 archivos cargados');
    await userEvent.click(screen.getByTestId('down-ventas-1'));
    expect(screen.getByTestId('item-ventas-1')).toHaveTextContent('sur.xlsx');
    expect(screen.getByTestId('live-region')).toHaveTextContent('“norte.xlsx” ahora es el archivo 2 de 2');
    await userEvent.upload(await screen.findByTestId('file-input-turnos'), xlsx('t.xlsx'));
    await waitFor(() => expect(screen.getByTestId('state-turnos')).toHaveTextContent('Cargado'));
    await userEvent.click(screen.getByTestId('continue-button'));
    await userEvent.click(await screen.findByTestId('process-button'));
    await screen.findByTestId('processing-view');
    const post = m.calls.find((c) => c.method === 'POST' && c.path === '/executions');
    const body = JSON.parse(post?.init.body as string) as { uploads: Record<string, unknown> };
    expect(body.uploads).toEqual({ ventas: ['up-sur.xlsx', 'up-norte.xlsx'], turnos: 'up-t.xlsx' });
  });

  it('quitar pide confirmación con el nombre y conserva los demás', async () => {
    setup();
    renderApp('/procesos/demo_prestamos');
    await userEvent.upload(await screen.findByTestId('file-input-ventas'), [xlsx('a.xlsx'), xlsx('b.xlsx')]);
    await waitFor(() => expect(screen.getByTestId('item-state-ventas-2')).toHaveTextContent('Correcto'));
    await userEvent.click(screen.getByTestId('remove-ventas-1'));
    expect(screen.getByRole('alertdialog')).toHaveTextContent('¿Quitar “a.xlsx”? Vas a tener que volver a cargarlo.');
    await userEvent.click(screen.getByTestId('confirm-yes'));
    expect(screen.getByTestId('item-ventas-1')).toHaveTextContent('b.xlsx');
    expect(screen.queryByTestId('item-ventas-2')).not.toBeInTheDocument();
  });

  it('exceso de archivos: sube hasta el máximo e informa TOO_MANY_FILES', async () => {
    const m = setup();
    renderApp('/procesos/demo_prestamos');
    await userEvent.upload(await screen.findByTestId('file-input-ventas'), ['1', '2', '3', '4', '5'].map((n) => xlsx(`v${n}.xlsx`)));
    expect(await screen.findByTestId('error-ventas')).toHaveTextContent('Cargaste 5 archivos en «Ventas (archivo de ejemplo)» y el máximo es 3. Quitá 2 para continuar.');
    await waitFor(() => expect(screen.getByTestId('item-state-ventas-3')).toHaveTextContent('Correcto'));
    expect(m.calls.filter((c) => c.path === '/uploads')).toHaveLength(3);
    expect(screen.getByTestId('max-ventas')).toHaveTextContent('Ya cargaste el máximo: 3 archivos.');
    expect(screen.getByTestId('pick-ventas')).toHaveAttribute('aria-disabled', 'true');
  });

  it('un archivo inválido bloquea la fuente sin perder los demás', async () => {
    setup();
    renderApp('/procesos/demo_prestamos');
    await userEvent.upload(await screen.findByTestId('file-input-turnos'), xlsx('t.xlsx'));
    await userEvent.upload(await screen.findByTestId('file-input-ventas'), [xlsx('ok.xlsx'), xlsx('malo.xlsx')]);
    await waitFor(() => expect(screen.getByTestId('item-state-ventas-2')).toHaveTextContent('Con errores'));
    expect(screen.getByTestId('issues-ventas-2')).toHaveTextContent('Falta la columna “importe”');
    expect(screen.getByTestId('issues-ventas-2')).toHaveTextContent('malo.xlsx');
    expect(screen.getByTestId('state-ventas')).toHaveTextContent('Error: 1 archivo para corregir');
    expect(screen.getByTestId('blocked-ventas')).toHaveTextContent('No se puede continuar hasta resolver “malo.xlsx” (archivo 2 de 2');
    expect(screen.getByTestId('continue-button')).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByTestId('continue-reason')).toHaveTextContent('Hay archivos para reemplazar');
    expect(screen.getByTestId('item-ventas-1')).toHaveTextContent('ok.xlsx');
    expect(screen.getByTestId('file-turnos')).toBeInTheDocument();
    // Reemplazar el inválido resuelve el bloqueo
    await userEvent.click(screen.getByTestId('replace-ventas-2'));
    await userEvent.upload(screen.getByTestId('replace-input-ventas'), xlsx('bueno.xlsx'));
    await waitFor(() => expect(screen.getByTestId('item-ventas-2')).toHaveTextContent('bueno.xlsx'));
    expect(screen.getByTestId('continue-button')).toHaveAttribute('aria-disabled', 'false');
  });
});

describe('Resultados: detalle por cruce', () => {
  const issuesBase = { code: 'UNMATCHED_ROWS', severity: 'warning' as const, input_id: null, step_id: 'c1', column: null, row_ref: null, count: 2, params: { side: 'left' } };

  it('muestra una línea por cruce, «Requiere revisión» y «No disponible» cuando falta', async () => {
    mockApi({
      'GET /me': () => jsonResponse(ME),
      'GET /executions/ex1': () => jsonResponse(makeExecution('succeeded_with_warnings', {
        issues: [issuesBase],
        summary: {
          processed: 14, matched: 12, unmatched: 2, duplicates: 0, excluded: 0,
          joins: [
            { step_id: 'c1', label: 'Cruce con turnos', left_rows: 14, matched: 12, unmatched_left: 2, duplicates_excluded: 1 },
            { step_id: 'c2', label: 'Cruce con sucursales', left_rows: 12, matched: 12, unmatched_left: 0, duplicates_excluded: 0 },
            { step_id: 'c3', label: null, matched: null, unmatched_left: null },
          ],
        },
        inputs: [
          { input_id: 'ventas', label: 'Ventas', upload_id: 'u1', original_filename: 'norte.xlsx', size_bytes: 1, row_count: 10, position: 1 },
          { input_id: 'ventas', label: 'Ventas', upload_id: 'u2', original_filename: 'sur.xlsx', size_bytes: 1, row_count: 4, position: 2 },
        ],
      })),
    });
    renderApp('/ejecuciones/ex1');
    await screen.findByTestId('result-title');
    expect(screen.getByTestId('join-line-c1')).toHaveTextContent('Cruce con turnos: 12 emparejadas, 2 sin coincidencia, 1 duplicada excluida');
    expect(screen.getByTestId('join-flag-c1')).toHaveTextContent('Requiere revisión');
    expect(screen.getByTestId('join-flag-c2')).toHaveTextContent('Sin registros para revisar en este cruce');
    expect(screen.getByTestId('join-line-c3')).toHaveTextContent('No disponible');
    expect(screen.getByTestId('join-c3')).toHaveTextContent('Cruce 3');
    expect(screen.getByTestId('used-files')).toHaveTextContent('Ventas: 2 archivos, 14 filas');
  });
});
