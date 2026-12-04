import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import type { AdminVersionView } from '../src/api/adminTypes';
import type { RecipeDefinition } from '../src/api/recipeDefinition';
import { editorConfig } from '../src/features/admin/useEditor';
import { ME, jsonResponse, mockApi, renderApp } from './helpers';

const base = (): RecipeDefinition => ({
  schema_version: '1.0', recipe_id: 'limpieza_demo', version: 1, display_name: 'Limpieza por columna', description: 'Ejemplo ficticio.',
  functional_validation: { status: 'pending', note: 'Ejemplo ficticio.' }, numeric: { rounding: 'half_up' },
  inputs: [{ id: 'datos', label: 'Datos', help: 'Ejemplo', required: true, formats: ['xlsx'], sheet: 'Hoja', header_row: 1,
    columns: [
      { name: 'codigo', header: 'Código', type: 'string', required: true },
      { name: 'nombre', header: 'Nombre', type: 'string', required: true },
      { name: 'importe', header: 'Importe', type: 'integer', required: true },
    ] }],
  steps: [{ id: 'seleccion', label: 'Seleccionar datos', op: 'select', input: 'datos', columns: ['codigo', 'nombre', 'importe'] }],
  outputs: { file_basename: 'limpieza_demo', null_label: '', sheets: [
    { dataset: 'seleccion', sheet_name: 'Resultado', columns: [{ source: 'codigo', header: 'Código' }, { source: 'nombre', header: 'Nombre' }, { source: 'importe', header: 'Importe' }], sort_by: ['nombre'] },
    { dataset: 'seleccion', sheet_name: 'Otra hoja', columns: [{ source: 'nombre', header: 'Nombre' }] },
  ] }, summary: { processed_input: 'datos' },
});
const view = (definition: RecipeDefinition): AdminVersionView => ({
  recipe_id: definition.recipe_id, version: 1, status: 'draft', source: 'admin', display_name: definition.display_name,
  definition, definition_sha256: 'sha', created_by: null, created_at: '', updated_at: '', published_at: null, published_by: null,
  validation: { valid: true, errors: [] }, last_test: null, can_publish: false, inputs: null,
});
let saved: RecipeDefinition[];
function setup(definition = base()) {
  saved = [];
  mockApi({
    'GET /me': () => jsonResponse(ME),
    'GET /admin/recipes/limpieza_demo/versions/1': () => jsonResponse(view(definition)),
    'POST /admin/recipes/validate': () => jsonResponse({ valid: true, errors: [] }),
    'PUT /admin/recipes/limpieza_demo/versions/1': ({ init }) => {
      const d = JSON.parse(init.body as string).definition as RecipeDefinition;
      saved.push(d); return jsonResponse(view(d));
    },
  });
}
async function open(u: ReturnType<typeof userEvent.setup>, step: number) {
  renderApp('/admin/recetas/limpieza_demo/versiones/1/editar');
  await u.click(await screen.findByTestId(`go-step-${step}`));
}
async function save(u: ReturnType<typeof userEvent.setup>) {
  await u.click(screen.getByTestId('save-button'));
  await waitFor(() => expect(screen.getByTestId('save-status')).toHaveTextContent('Guardado a las'));
}
beforeEach(() => { editorConfig.validateDebounceMs = 5; });
afterEach(() => vi.unstubAllGlobals());

it('preprocesa solo las columnas elegidas y permite reglas diferentes con una vista de antes y después', async () => {
  setup(); const u = userEvent.setup(); await open(u, 2);
  await u.click(screen.getByRole('button', { name: 'Preprocesar celdas de «Código»' }));
  const source = screen.getByTestId('source-card-0');
  let cleaning = within(source).getByRole('group', { name: 'Limpieza del texto' });
  await u.click(within(cleaning).getByRole('checkbox', { name: 'Dejar solo los números' }));
  await u.type(within(cleaning).getByLabelText('Probá con un ejemplo'), '00-123');
  expect(within(cleaning).getByTestId('cleaning-preview')).toHaveTextContent('Antes: “00-123” → Después: “00123”');
  await u.click(screen.getByRole('button', { name: /^Preprocesar celdas de «Código»/ }));
  await u.click(screen.getByRole('button', { name: 'Preprocesar celdas de «Nombre»' }));
  cleaning = within(source).getByRole('group', { name: 'Limpieza del texto' });
  await u.click(within(cleaning).getByRole('checkbox', { name: 'Pasar a minúsculas' }));
  await u.type(within(cleaning).getByLabelText('Probá con un ejemplo'), 'ANA PEREZ');
  expect(within(cleaning).getByTestId('cleaning-preview')).toHaveTextContent('Después: “ana perez”');
  await save(u);
  expect(saved[0]!.inputs[0]!.columns.map((c) => c.normalize)).toEqual([['digits_only'], ['lower'], undefined]);
  expect(saved[0]!.outputs).toEqual(base().outputs);
  expect(screen.queryByRole('button', { name: 'Preprocesar celdas de «Importe»' })).not.toBeInTheDocument();
});

it('posprocesa por columna y por hoja sin cambiar el cruce ni las reglas de las entradas', async () => {
  const def = base(); def.inputs[0]!.columns[0]!.normalize = ['trim'];
  setup(def); const u = userEvent.setup(); await open(u, 4);
  const sheet = screen.getByTestId('sheet-0');
  const code = within(sheet).getByTestId('ocol-0-0');
  const name = within(sheet).getByTestId('ocol-0-1');
  await u.click(within(code).getByRole('button', { name: 'Posprocesar celdas de «Código»' }));
  await u.click(within(code).getByRole('checkbox', { name: 'Quitar guiones' }));
  await u.type(within(code).getByLabelText('Probá con un ejemplo'), '00-123');
  expect(within(code).getByTestId('cleaning-preview')).toHaveTextContent('Después: “00123”');
  await u.click(within(name).getByRole('button', { name: 'Posprocesar celdas de «Nombre»' }));
  await u.click(within(name).getByRole('checkbox', { name: 'Pasar a mayúsculas' }));
  await u.type(within(name).getByLabelText('Probá con un ejemplo'), 'Ana Perez');
  expect(within(name).getByTestId('cleaning-preview')).toHaveTextContent('Después: “ANA PEREZ”');
  await save(u);
  expect(saved[0]!.outputs.sheets[0]!.columns.map((c) => c.normalize)).toEqual([[{ fn: 'remove_chars', chars: '-' }], ['upper'], undefined]);
  expect(saved[0]!.outputs.sheets[1]).toEqual(def.outputs.sheets[1]);
  expect(saved[0]!.inputs).toEqual(def.inputs);
  expect(saved[0]!.steps).toEqual(def.steps);
  expect(saved[0]!.outputs.sheets[0]!.sort_by).toEqual(['nombre']);
  expect(within(sheet).queryByRole('button', { name: 'Posprocesar celdas de «Importe»' })).not.toBeInTheDocument();
  await u.click(within(code).getByRole('button', { name: 'Quitar posprocesamiento de «Código»' }));
  await save(u);
  expect(saved.at(-1)!.outputs.sheets[0]!.columns[0]!.normalize).toBeUndefined();
  expect(saved.at(-1)!.outputs.sheets[0]!.columns[1]!.normalize).toEqual(['upper']);
});

it('guarda las reglas parametrizadas y ubica el error de posprocesamiento en Salidas', async () => {
  setup(); const u = userEvent.setup(); await open(u, 4);
  const code = screen.getByTestId('ocol-0-0');
  await u.click(within(code).getByRole('button', { name: 'Posprocesar celdas de «Código»' }));
  await u.click(within(code).getByRole('button', { name: 'Agregar: Quitar caracteres' }));
  expect(screen.getByTestId('next-button')).toHaveAttribute('aria-disabled', 'true');
  await u.click(within(code).getByRole('button', { name: /^Posprocesar celdas/ }));
  await u.click(screen.getByTestId('next-button'));
  const summary = screen.getByTestId('error-summary-step');
  const item = within(summary).getAllByRole('listitem').find((li) => li.textContent?.includes('posprocesamiento de «Código»'))!;
  await u.click(within(item).getByRole('button', { name: 'Ir al campo' }));
  const field = await within(code).findByLabelText(/Caracteres a quitar/);
  await waitFor(() => expect(field).toHaveFocus());
  await u.type(field, '-.');
  expect(screen.getByTestId('next-button')).not.toHaveAttribute('aria-disabled', 'true');
  await save(u);
  expect(saved[0]!.outputs.sheets[0]!.columns[0]!.normalize).toEqual([{ fn: 'remove_chars', chars: '-.' }]);
});

it('las casillas reflejan reglas ya guardadas, se pueden desactivar y permiten primera letra de cada palabra', async () => {
  const def = base();
  def.outputs.sheets[0]!.columns[1]!.normalize = ['upper'];
  setup(def); const u = userEvent.setup(); await open(u, 4);
  const name = screen.getByTestId('ocol-0-1');
  await u.click(within(name).getByRole('button', { name: /^Posprocesar celdas/ }));
  expect(within(name).getByRole('checkbox', { name: 'Pasar a mayúsculas' })).toBeChecked();
  await u.click(within(name).getByRole('checkbox', { name: 'Pasar a mayúsculas' }));
  await u.click(within(name).getByRole('checkbox', { name: 'Primera Letra En Mayúscula' }));
  await u.type(within(name).getByLabelText('Probá con un ejemplo'), 'aNA peREZ');
  expect(within(name).getByTestId('cleaning-preview')).toHaveTextContent('Después: “Ana Perez”');
  await save(u);
  expect(saved[0]!.outputs.sheets[0]!.columns[1]!.normalize).toEqual(['capitalize']);
});
