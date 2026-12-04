import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { AdminVersionView, ExcelInspection } from '../src/api/adminTypes';
import type { RecipeDefinition } from '../src/api/recipeDefinition';
import { emptyDefinition } from '../src/features/admin/model';
import { detectedColumns, mergeWorkbookSampleErrors, workbookSampleErrors } from '../src/features/admin/WorkbookSamples';
import { editorConfig } from '../src/features/admin/useEditor';
import { ME, jsonResponse, mockApi, renderApp, xlsx } from './helpers';

const sheets = [{ name: 'Portada', index: 0, hidden: false }, { name: 'Datos', index: 1, hidden: false }, { name: 'Otras filas', index: 2, hidden: false }];
const column = (header: string, letter: string, sample = ['EJEMPLO_FICTICIO']): ExcelInspection['columns'][number] => ({ header, letter, selectable: true, reason: null, sample });
const metadata = (filename = 'ventas.xlsx'): ExcelInspection => ({ filename, sheets, sheet: null, header_row: null, columns: [], blank_headers: [] });
const inspection = (sheet: string, row: number): ExcelInspection => ({
  ...metadata(), sheet, header_row: row,
  columns: sheet === 'Otras filas' ? [column('Documento externo', 'A'), column('Canal', 'B')]
    : row === 3 ? [column('Documento', 'A', ['000123']), column('Monto', 'B')]
    : [column('Título de presentación', 'A')],
});
const view = (definition: RecipeDefinition): AdminVersionView => ({
  recipe_id: definition.recipe_id, version: 1, status: 'draft', source: 'admin', display_name: definition.display_name,
  definition, definition_sha256: 'hash', created_by: null, created_at: '', updated_at: '', published_at: null,
  published_by: null, validation: { valid: true, errors: [] }, last_test: null, can_publish: false, inputs: null,
});
const base = (): RecipeDefinition => ({ ...emptyDefinition('mi_proceso', 'Mi proceso', 'Cruce de ejemplo'), numeric: { rounding: 'half_up' } });
let saved: RecipeDefinition[];
function setup(def = base(), inspect = (form: FormData) => {
  const file = form.get('file') as File;
  const sheet = form.get('sheet') as string | null;
  const row = Number(form.get('header_row'));
  return jsonResponse(sheet ? inspection(sheet, row) : metadata(file.name));
}) {
  saved = [];
  return mockApi({
    'GET /me': () => jsonResponse(ME),
    'GET /admin/recipes/mi_proceso/versions/1': () => jsonResponse(view(def)),
    'POST /admin/recipes/inspect-excel': ({ init }) => inspect(init.body as FormData),
    'POST /admin/recipes/validate': () => jsonResponse({ valid: true, errors: [] }),
    'PUT /admin/recipes/mi_proceso/versions/1': ({ init }) => {
      const d = (JSON.parse(init.body as string) as { definition: RecipeDefinition }).definition;
      saved.push(d); return jsonResponse(view(d));
    },
  });
}
async function start(u: ReturnType<typeof userEvent.setup>) {
  renderApp('/admin/recetas/mi_proceso/versiones/1/editar');
  await screen.findByTestId('step-title');
  await u.click(screen.getByTestId('go-step-2'));
}
async function configure(u: ReturnType<typeof userEvent.setup>, ix: number, sheet: string, row: string) {
  const card = screen.getByTestId(`source-card-${ix}`);
  await u.selectOptions(within(card).getByLabelText(/Hoja del Excel/), sheet);
  await u.clear(within(card).getByLabelText(/Fila donde están los títulos/));
  await u.type(within(card).getByLabelText(/Fila donde están los títulos/), row);
  await within(card).findByRole('button', { name: 'Usar columnas seleccionadas' });
  return card;
}

beforeEach(() => { editorConfig.validateDebounceMs = 5; });
afterEach(() => vi.unstubAllGlobals());

describe('Fuentes desde Excel', () => {
  it('muestra una confirmación pendiente por archivo y el resumen abre, enfoca y resalta el botón correcto', async () => {
    setup(); const u = userEvent.setup(); await start(u);
    await u.upload(screen.getByLabelText('Excel de muestra'), [xlsx('anses.xlsx'), xlsx('renaper.xlsx')]);
    await screen.findByTestId('source-card-1');
    const first = await configure(u, 0, 'Datos', '3');
    const second = await configure(u, 1, 'Datos', '3');
    await u.click(screen.getByTestId('go-step-3'));
    const summary = screen.getByTestId('error-summary-step');
    expect(summary).toHaveTextContent('2 acciones pendientes');
    expect(summary).toHaveClass('tone-warning');
    expect(within(summary).getAllByRole('listitem')).toHaveLength(2);
    expect(summary).not.toHaveTextContent('Agregá al menos una columna');
    expect(within(first).getByText('1 acción pendiente')).toBeInTheDocument();
    expect(first).not.toHaveTextContent('2 errores');
    expect(first).toHaveTextContent('Falta confirmar la selección de «anses»');

    // El enlace también funciona cuando el operador plegó la fuente.
    await u.click(within(first).getByRole('button', { name: 'Fuente 1 de 2: anses' }));
    expect(within(first).queryByRole('button', { name: 'Usar columnas seleccionadas' })).not.toBeInTheDocument();
    const firstItem = within(summary).getAllByRole('listitem')[0]!;
    expect(firstItem).toHaveTextContent('«anses»');
    expect(firstItem).toHaveTextContent('Pulsá «Usar columnas seleccionadas»');
    await u.click(within(firstItem).getByRole('button', { name: 'Ir al campo' }));
    const applyFirst = await within(first).findByRole('button', { name: 'Usar columnas seleccionadas' });
    await waitFor(() => expect(applyFirst).toHaveFocus());
    expect(applyFirst.closest('.sample-confirmation')).toHaveClass('field-attention');
    await u.click(applyFirst);
    expect(screen.getByTestId('error-summary-step')).toHaveTextContent('1 acción pendiente');
    expect(screen.getByTestId('error-summary-step')).not.toHaveTextContent('«anses»');
    expect(within(first).queryByText(/Falta confirmar la selección/)).not.toBeInTheDocument();
    await u.click(within(second).getByRole('button', { name: 'Usar columnas seleccionadas' }));
    expect(screen.queryByTestId('error-summary-step')).not.toBeInTheDocument();
    expect(screen.getByTestId('next-button')).not.toHaveAttribute('aria-disabled', 'true');
  });

  it('abre los ajustes de una columna para enfocar el campo con un error de tipo', async () => {
    setup(); const u = userEvent.setup(); await start(u);
    await u.upload(screen.getByLabelText('Excel de muestra'), xlsx('ejemplo.xlsx'));
    await screen.findByTestId('source-card-0');
    const card = await configure(u, 0, 'Datos', '3');
    await u.click(within(card).getByRole('button', { name: 'Usar columnas seleccionadas' }));
    const col = within(card).getByTestId('col-0-1');
    await u.selectOptions(within(col).getByRole('combobox'), 'decimal');
    expect(within(card).queryByLabelText(/Cantidad de decimales/)).not.toBeInTheDocument();
    await u.click(screen.getByTestId('next-button'));
    const summary = screen.getByTestId('error-summary-step');
    const item = within(summary).getAllByRole('listitem').find((li) => li.textContent?.includes('cantidad de decimales'))!;
    await u.click(within(item).getByRole('button', { name: 'Ir al campo' }));
    const field = await within(card).findByLabelText(/Cantidad de decimales/);
    await waitFor(() => expect(field).toHaveFocus());
    expect(field.closest('.field')).toHaveClass('field-attention');
  });

  it('carga varios archivos, elige hojas reales y encabezados, selecciona columnas y las ofrece para cruzar', async () => {
    const mock = setup();
    const u = userEvent.setup();
    await start(u);
    await u.upload(screen.getByLabelText('Excel de muestra'), [xlsx('ventas.xlsx'), xlsx('turnos.xlsx')]);
    const first = await screen.findByTestId('source-card-0');
    await screen.findByTestId('source-card-1');
    expect(within(first).getByRole('combobox', { name: /Hoja del Excel/ })).toHaveValue('');
    expect(within(first).getAllByRole('option').map((o) => o.textContent)).toContain('Otras filas');
    const ventas = await configure(u, 0, 'Datos', '3');
    expect(ventas).toHaveTextContent('Los datos se leen desde la fila 4 hacia abajo');
    expect(ventas).toHaveTextContent('000123');
    await u.click(within(ventas).getByRole('checkbox', { name: 'Usar Monto (columna B)' }));
    expect(screen.getByTestId('next-button')).toHaveAttribute('aria-disabled', 'true');
    await u.click(within(ventas).getByRole('button', { name: 'Usar columnas seleccionadas' }));
    const turnos = await configure(u, 1, 'Otras filas', '2');
    await u.click(within(turnos).getByRole('button', { name: 'Usar columnas seleccionadas' }));
    await u.click(screen.getByTestId('go-step-3'));
    expect(await screen.findByTestId('step-title')).toHaveTextContent('Paso 3');
    expect(saved.at(-1)!.inputs[0]).toMatchObject({ sheet: 'Datos', header_row: 3, columns: [{ header: 'Documento', name: 'documento', type: 'string' }] });
    expect(saved.at(-1)!.inputs[1]!.columns.map((c) => c.header)).toEqual(['Documento externo', 'Canal']);
    expect(JSON.stringify(saved)).not.toContain('EJEMPLO_FICTICIO');
    expect(JSON.stringify(saved)).not.toContain('000123');

    await u.click(screen.getByTestId('add-step'));
    await u.click(screen.getByTestId('add-join'));
    await u.selectOptions(screen.getByLabelText(/Datos principales/), 'ventas');
    await u.selectOptions(screen.getByLabelText(/Buscar los datos en/), 'turnos');
    await u.click(screen.getByTestId('add-key-0'));
    await u.selectOptions(screen.getByRole('combobox', { name: /Columna en ventas/ }), 'documento');
    await u.selectOptions(screen.getByRole('combobox', { name: /Columna en turnos/ }), 'documento_externo');
    expect(screen.getByRole('button', { name: /Limpiar las claves del cruce/ })).toBeInTheDocument();

    const inspected = mock.calls.filter((c) => c.path === '/admin/recipes/inspect-excel').length;
    await u.click(screen.getByTestId('go-step-2'));
    expect(await screen.findAllByRole('button', { name: 'Columnas aplicadas' })).toHaveLength(2);
    expect(mock.calls.filter((c) => c.path === '/admin/recipes/inspect-excel')).toHaveLength(inspected);
  });

  it('permite usar dos hojas del mismo Excel con filas de encabezado independientes', async () => {
    setup(); const u = userEvent.setup(); await start(u);
    await u.upload(screen.getByLabelText('Excel de muestra'), xlsx('libro.xlsx'));
    await screen.findByTestId('source-card-0');
    const first = await configure(u, 0, 'Datos', '3');
    await u.click(within(first).getByRole('button', { name: 'Usar columnas seleccionadas' }));
    await u.click(within(first).getByRole('button', { name: 'Usar otra hoja de este Excel' }));
    const second = await configure(u, 1, 'Otras filas', '5');
    await u.click(within(second).getByRole('button', { name: 'Usar columnas seleccionadas' }));
    await u.click(screen.getByTestId('save-button'));
    await waitFor(() => expect(saved.at(-1)?.inputs).toHaveLength(2));
    const sources = saved.at(-1)!.inputs;
    expect(sources.map((i) => [i.sheet, i.header_row])).toEqual([['Datos', 3], ['Otras filas', 5]]);
    expect(sources.map((i) => i.example_filename)).toEqual(['libro.xlsx', 'libro.xlsx']);
    expect(sources[0]!.id).not.toBe(sources[1]!.id);
  });

  it('conserva tipos y preprocesamiento al releer una fuente, y mantiene los pasos posteriores', async () => {
    const def = base();
    def.inputs = [{ id: 'ventas', label: 'Ventas', help: 'Ayuda', required: true, formats: ['xlsx'], sheet: 'Datos', header_row: 3,
      columns: [{ name: 'doc_original', header: 'Documento', type: 'string', required: true, allow_null: false, normalize: ['trim', { fn: 'remove_chars', chars: '-' }] }] }];
    def.steps = [{ id: 'limpieza_final', op: 'normalize', input: 'ventas', columns: { doc_original: ['upper'] }, into: { doc_original: 'doc_limpio' } }];
    setup(def); const u = userEvent.setup(); await start(u);
    await u.upload(screen.getByLabelText('Excel de muestra para Ventas'), xlsx('nueva.xlsx'));
    const card = screen.getByTestId('source-card-0');
    await within(card).findByRole('button', { name: 'Usar columnas seleccionadas' });
    expect(within(card).getByRole('checkbox', { name: 'Usar Documento (columna A)' })).toBeChecked();
    expect(within(card).getByRole('checkbox', { name: 'Usar Monto (columna B)' })).not.toBeChecked();
    await u.click(within(card).getByRole('button', { name: 'Usar columnas seleccionadas' }));
    await u.click(screen.getByTestId('save-button'));
    await waitFor(() => expect(saved).toHaveLength(1));
    expect(saved[0]!.inputs[0]!.columns).toEqual(def.inputs[0]!.columns);
    expect(saved[0]!.steps).toEqual(def.steps);

    await u.click(within(card).getByRole('checkbox', { name: 'Usar Documento (columna A)' }));
    await u.click(within(card).getByRole('checkbox', { name: 'Usar Monto (columna B)' }));
    await u.click(within(card).getByRole('button', { name: 'Usar columnas seleccionadas' }));
    expect(await screen.findByRole('alertdialog')).toHaveTextContent('columnas que usan otros pasos');
    await u.click(screen.getByTestId('confirm-no'));
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(within(card).getByTestId('col-0-0')).toHaveTextContent('Documento');
  });

  it('no permite seleccionar títulos ambiguos y muestra errores por archivo sin perder los otros', async () => {
    setup(base(), (form) => {
      if ((form.get('file') as File).name === 'roto.xlsx') return jsonResponse({ error: { code: 'FILE_CORRUPT' } }, 422);
      if (!form.get('sheet')) return jsonResponse(metadata());
      return jsonResponse({ ...inspection('Datos', 3), blank_headers: ['C'], columns: [
        column('Documento', 'A'), { ...column('Repetido', 'B'), selectable: false, reason: 'duplicate' },
        { ...column('Repetido', 'D'), selectable: false, reason: 'duplicate' },
      ] });
    });
    const u = userEvent.setup(); await start(u);
    await u.upload(screen.getByLabelText('Excel de muestra'), [xlsx('roto.xlsx'), xlsx('bien.xlsx')]);
    expect(await screen.findByRole('alert')).toHaveTextContent('roto.xlsx');
    const card = await configure(u, 0, 'Datos', '3');
    expect(within(card).getByRole('checkbox', { name: 'Usar Repetido (columna B)' })).toBeDisabled();
    expect(within(card).getByRole('checkbox', { name: 'Usar Repetido (columna D)' })).toBeDisabled();
    expect(card).toHaveTextContent('Se omitieron columnas sin título: C');
    expect(screen.queryByTestId('source-card-1')).not.toBeInTheDocument();
  });

  it('bloquea el avance después de cambiar la fila hasta aplicar su nueva selección', async () => {
    setup(); const u = userEvent.setup(); await start(u);
    await u.upload(screen.getByLabelText('Excel de muestra'), xlsx('ventas.xlsx'));
    await screen.findByTestId('source-card-0');
    const card = await configure(u, 0, 'Datos', '3');
    await u.click(within(card).getByRole('button', { name: 'Usar columnas seleccionadas' }));
    await u.clear(within(card).getByLabelText(/Fila donde están los títulos/));
    await u.type(within(card).getByLabelText(/Fila donde están los títulos/), '1');
    await u.click(screen.getByTestId('go-step-3'));
    expect(screen.getByTestId('step-title')).toHaveTextContent('Paso 2');
    await within(card).findByRole('checkbox', { name: 'Usar Título de presentación (columna A)' });
    expect(screen.getByTestId('next-button')).toHaveAttribute('aria-disabled', 'true');
    expect(within(card).queryByRole('checkbox', { name: 'Usar Documento (columna A)' })).not.toBeInTheDocument();
  });
});

it('los nombres internos nuevos no colisionan con columnas conservadas de igual nombre generado', () => {
  const input = { id: 'fuente', label: 'x', help: '', required: true, formats: ['xlsx'] as ['xlsx'], columns: [
    { name: 'monto', header: 'Importe anterior', type: 'decimal' as const, required: true, scale: 2, decimal_separator: ',' as const },
  ] };
  const result = detectedColumns(input, { ...inspection('Datos', 3), columns: [column('Monto', 'A'), column('Importe anterior', 'B')] }, ['Monto', 'Importe anterior']);
  expect(result.map((c) => c.name)).toEqual(['monto_2', 'monto']);
  expect(result[1]).toMatchObject({ type: 'decimal', scale: 2, decimal_separator: ',' });
});

it('la causa de una muestra pendiente reemplaza solo los errores genéricos correspondientes', () => {
  const def = base();
  def.inputs = [{ id: 'fuente', label: 'Ejemplo', help: '', required: true, formats: ['xlsx'], sheet: 'Datos', header_row: 3, columns: [] }];
  const pending = workbookSampleErrors(def, {
    fuente: { file: xlsx('ejemplo.xlsx'), info: metadata(), inspection: inspection('Datos', 3), selected: ['Documento'] },
  });
  const errors = mergeWorkbookSampleErrors(def, [
    { path: 'inputs.0.columns', code: 'LOCAL', message_es: 'Agregá al menos una columna' },
    { path: 'inputs.0.columns', code: 'too_short', message_es: 'Faltan columnas' },
    { path: 'inputs.0.label', code: 'invalid_value', message_es: 'El nombre es inválido' },
    { path: 'outputs.sheets', code: 'too_short', message_es: 'Falta una hoja de salida' },
  ], pending);
  expect(errors).toHaveLength(3);
  expect(errors.map((e) => e.path)).toEqual(['inputs.0.label', 'outputs.sheets', 'inputs.0.columns.apply']);
});
