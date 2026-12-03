import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import type { ArtifactPreview } from '../src/api/types';
import { ResultPreview } from '../src/components/ResultPreview';
import { ME, jsonResponse, makeExecution, mockApi, renderApp } from './helpers';
import seedRaw from '../../recipes/examples/demo_prestamos.json?raw';
import type { RecipeDefinition } from '../src/api/recipeDefinition';
import type { AdminVersionView } from '../src/api/adminTypes';

const artifacts = makeExecution('succeeded').artifacts;
const reportPath = '/executions/ex1/artifacts/a-report/preview';
const issuesPath = '/executions/ex1/artifacts/a-issues/preview';
const preview = (over: Partial<ArtifactPreview> = {}): ArtifactPreview => ({
  artifact_id: 'a-report', kind: 'report', sheets: ['Resumen', 'Detalle'], sheet: 'Resumen',
  columns: ['Código', 'Importe', 'Fecha'], rows: [['000123', '1.234,50', '03/12/2026']],
  offset: 0, page_size: 50, has_more: false, truncated_columns: false, truncated_cells: false, ...over,
});
const mount = () => render(<ResultPreview executionId="ex1" artifacts={artifacts} />);
afterEach(() => vi.unstubAllGlobals());

it('muestra el reporte automáticamente y conserva los valores formateados sin iniciar una descarga', async () => {
  const m = mockApi({ [`GET ${reportPath}`]: () => jsonResponse(preview()) });
  mount();
  const table = await screen.findByRole('table');
  expect(within(table).getByRole('columnheader', { name: 'Código' })).toBeInTheDocument();
  expect(table).toHaveTextContent('000123');
  expect(table).toHaveTextContent('1.234,50');
  expect(table).toHaveTextContent('03/12/2026');
  expect(screen.getByText('Filas de Excel 2 a 2 · 1 fila en esta página')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Filas anteriores' })).toBeDisabled();
  expect(screen.getByRole('button', { name: 'Filas siguientes' })).toBeDisabled();
  expect(m.calls).toHaveLength(1);
  expect(m.calls[0]!.path).toBe(`${reportPath}?offset=0&page_size=50`);
});

it('permite recorrer filas y restablece la primera página al cambiar de hoja', async () => {
  const m = mockApi({ [`GET ${reportPath}`]: ({ url }) => {
    const params = new URL(url, 'http://demo').searchParams;
    const offset = Number(params.get('offset'));
    const sheet = params.get('sheet') ?? 'Resumen';
    return jsonResponse(preview({ offset, sheet, has_more: offset === 0, rows: [[`${sheet} fila ${offset + 1}`, '0', '']] }));
  } });
  mount(); const u = userEvent.setup();
  await screen.findByRole('table');
  await u.click(screen.getByRole('button', { name: 'Filas siguientes' }));
  await screen.findByText('Resumen fila 51');
  expect(screen.getByRole('button', { name: 'Filas siguientes' })).toBeDisabled();
  expect(screen.getByText('Filas de Excel 52 a 52 · 1 fila en esta página')).toBeInTheDocument();
  await u.selectOptions(screen.getByLabelText('Hoja de la vista previa'), 'Detalle');
  await screen.findByText('Detalle fila 1');
  expect(screen.queryByText('Resumen fila 51')).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Filas anteriores' })).toBeDisabled();
  expect(m.calls.at(-1)!.path).toContain('offset=0&page_size=50&sheet=Detalle');
});

it('permite consultar las inconsistencias en pantalla y elegir sus hojas', async () => {
  mockApi({
    [`GET ${reportPath}`]: () => jsonResponse(preview()),
    [`GET ${issuesPath}`]: ({ url }) => {
      const sheet = new URL(url, 'http://demo').searchParams.get('sheet') ?? 'Resumen';
      return jsonResponse(preview({ artifact_id: 'a-issues', kind: 'issues', sheets: ['Resumen', 'Observaciones', 'Detalle'], sheet,
        columns: ['Motivo'], rows: [[sheet === 'Detalle' ? 'Registro ficticio sin coincidencia' : 'Hay registros para revisar']] }));
    },
  });
  mount(); const u = userEvent.setup(); await screen.findByRole('table');
  await u.selectOptions(screen.getByLabelText('Archivo de la vista previa'), 'a-issues');
  await screen.findByText('Hay registros para revisar');
  expect(screen.queryByText('000123')).not.toBeInTheDocument();
  await u.selectOptions(screen.getByLabelText('Hoja de la vista previa'), 'Detalle');
  expect(await screen.findByText('Registro ficticio sin coincidencia')).toBeInTheDocument();
});

it('muestra un error accionable y permite reintentar la vista previa', async () => {
  let attempts = 0;
  mockApi({ [`GET ${reportPath}`]: () => ++attempts === 1
    ? jsonResponse({ error: { code: 'PREVIEW_UNAVAILABLE' } }, 422) : jsonResponse(preview()) });
  mount(); const u = userEvent.setup();
  expect(await screen.findByRole('alert')).toHaveTextContent('No pudimos mostrar la vista previa');
  await u.click(screen.getByRole('button', { name: 'Reintentar vista previa' }));
  expect(await screen.findByRole('table')).toHaveTextContent('000123');
  expect(screen.queryByRole('alert')).not.toBeInTheDocument();
});

it('distingue una hoja sin datos y comunica los límites de visualización', async () => {
  mockApi({ [`GET ${reportPath}`]: () => jsonResponse(preview({ rows: [], truncated_cells: true, truncated_columns: true })) });
  mount();
  expect(await screen.findByText('Esta hoja no tiene filas de datos para mostrar en esta página.')).toBeInTheDocument();
  expect(screen.queryByRole('table')).not.toBeInTheDocument();
  expect(screen.getByText('La vista previa muestra las primeras 200 columnas de esta hoja.')).toBeInTheDocument();
  expect(screen.getByText(/500 caracteres/)).toBeInTheDocument();
});

it('los valores se muestran como texto, sin ejecutar HTML de las celdas', async () => {
  const html = '<img src=x onerror=alert(1)>';
  mockApi({ [`GET ${reportPath}`]: () => jsonResponse(preview({ rows: [[html, '=1+1', '0']] })) });
  mount();
  expect(await screen.findByText(html)).toBeInTheDocument();
  expect(screen.getByText('=1+1')).toBeInTheDocument();
  expect(document.querySelector('img')).toBeNull();
});

it('descarta una respuesta anterior al desmontar la vista y mostrar otra ejecución', async () => {
  let resolveFirst: (value: Response) => void;
  mockApi({
    [`GET ${reportPath}`]: () => new Promise<Response>((resolve) => { resolveFirst = resolve; }),
    'GET /executions/ex2/artifacts/a-report/preview': () => jsonResponse(preview({ rows: [['OTRO RESULTADO', '', '']] })),
  });
  const component = mount();
  component.rerender(<ResultPreview key="otra-ejecucion" executionId="ex2" artifacts={artifacts} />);
  await screen.findByText('OTRO RESULTADO');
  resolveFirst!(jsonResponse(preview({ rows: [['RESULTADO ANTERIOR', '', '']] })));
  await waitFor(() => expect(screen.queryByText('RESULTADO ANTERIOR')).not.toBeInTheDocument());
});

it('el editor abre la vista previa al mostrar una prueba terminada', async () => {
  const definition = JSON.parse(seedRaw) as RecipeDefinition;
  const version: AdminVersionView = {
    recipe_id: definition.recipe_id, display_name: definition.display_name, version: 1, status: 'draft', source: 'admin',
    definition, definition_sha256: 'sha', created_by: null, created_at: '', updated_at: '', published_at: null, published_by: null,
    validation: { valid: true, errors: [] }, can_publish: true, inputs: null,
    last_test: { execution_id: 'ex1', status: 'succeeded_with_warnings', finished_at: null, matches_current_definition: true },
  };
  mockApi({
    'GET /me': () => jsonResponse(ME),
    [`GET /admin/recipes/${definition.recipe_id}/versions/1`]: () => jsonResponse(version),
    'GET /executions/ex1': () => jsonResponse(makeExecution('succeeded_with_warnings')),
    [`GET ${reportPath}`]: () => jsonResponse(preview()),
  });
  renderApp(`/admin/recetas/${definition.recipe_id}/versiones/1/editar`);
  const u = userEvent.setup(); await u.click(await screen.findByTestId('go-step-5'));
  expect(await screen.findByRole('table')).toHaveTextContent('000123');
  expect(screen.getByTestId('test-status')).toHaveTextContent('Prueba terminada con observaciones');
  expect(screen.getByRole('button', { name: 'Descargar reporte de la prueba' })).toBeInTheDocument();
});
