import seedRaw from '../../recipes/examples/demo_consolidado.json?raw';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { AdminVersionView } from '../src/api/adminTypes';
import type { RecipeDefinition } from '../src/api/recipeDefinition';
import { pollConfig } from '../src/features/executions/usePolling';
import { editorConfig } from '../src/features/admin/useEditor';
import { clearAllDrafts } from '../src/lib/drafts';
import { ME, type Handler, jsonResponse, makeExecution, mockApi, renderApp, xlsx } from './helpers';

const ADMIN = { ...ME, username: 'admin_demo', display_name: 'Administrador Demo', role: 'admin' as const };

function view(def: RecipeDefinition, over: Partial<AdminVersionView> = {}): AdminVersionView {
  return {
    recipe_id: def.recipe_id, version: 1, status: 'draft', source: 'admin', display_name: def.display_name,
    definition: def, definition_sha256: 'sha-a', created_by: { user_id: 'u9', display_name: 'María Pérez' },
    created_at: '2026-11-30T09:00:00-03:00', updated_at: '2026-11-30T09:02:00-03:00', published_at: null, published_by: null,
    validation: { valid: true, errors: [] }, last_test: null, can_publish: false, inputs: null, ...over,
  };
}

const col = (name: string, header: string, type: 'string' | 'integer' = 'string') => ({ name, header, type, required: true, allow_null: false });
const src = (id: string, label: string, sheet: string, cols = [col('operacion', 'Operación')]) => ({
  id, label, help: 'Ayuda', required: true, formats: ['xlsx'] as ['xlsx'], sheet, header_row: 1, columns: cols,
});

/** Receta ficticia completa: no hay "falta elegir" locales. */
const FULL: RecipeDefinition = {
  schema_version: '1.0', recipe_id: 'mi_proceso', version: 1, display_name: 'Mi proceso', description: 'Cruza dos archivos.',
  functional_validation: { status: 'pending', note: 'PENDIENTE_VALIDACIÓN_FUNCIONAL' }, numeric: { rounding: 'half_up' },
  inputs: [src('ventas', 'Ventas', 'Ventas', [col('operacion', 'Operación'), col('importe', 'Importe', 'integer')]), src('turnos', 'Turnos', 'Turnos', [col('operacion', 'Operación'), col('canal', 'Canal')])],
  steps: [{ id: 'cruce', op: 'join', label: 'Cruce con turnos', left: 'ventas', right: 'turnos', on: ['operacion'], how: 'left', cardinality: 'N:1', on_unmatched: 'report', on_duplicate_key: 'report' }],
  outputs: { file_basename: 'mi_reporte', null_label: '', sheets: [{ dataset: 'cruce', sheet_name: 'Resumen', columns: [{ source: 'operacion', header: 'Operación' }] }] },
  summary: { processed_input: 'ventas', match_steps: ['cruce'] },
};
const TEST_INPUTS = [
  { input_id: 'ventas', label: 'Ventas', help: 'a', required: true, formats: ['xlsx'], accept: '.xlsx', max_size_bytes: 1e7 },
  { input_id: 'turnos', label: 'Turnos', help: 'b', required: true, formats: ['xlsx'], accept: '.xlsx', max_size_bytes: 1e7 },
];

beforeEach(() => { editorConfig.validateDebounceMs = 2; pollConfig.initialMs = 5; pollConfig.maxMs = 10; clearAllDrafts(); });
afterEach(() => vi.unstubAllGlobals());

const body = (init: RequestInit) => JSON.parse(init.body as string) as { definition: RecipeDefinition };
const ok = () => jsonResponse({ valid: true, errors: [] });

describe('Navegación', () => {
  it('el auditor no ve «Recetas» ni puede abrir la ruta; operador y admin sí (ADR-0017)', async () => {
    const AUDITOR = { ...ME, username: 'auditor_demo', display_name: 'Auditor Demo', role: 'auditor' as const, permissions: ['recipes:read', 'executions:read_sector'] };
    mockApi({ 'GET /me': () => jsonResponse(AUDITOR), 'GET /recipes': () => jsonResponse({ items: [] }) });
    renderApp('/');
    await waitFor(() => expect(screen.getByTestId('user-info')).toHaveTextContent('Auditor Demo'));
    expect(screen.queryByRole('link', { name: 'Recetas' })).not.toBeInTheDocument();
    vi.unstubAllGlobals();
    mockApi({ 'GET /me': () => jsonResponse(AUDITOR) });
    renderApp('/admin/recetas');
    expect(await screen.findByRole('heading', { name: 'No tenés permiso para esta sección' })).toBeInTheDocument();
    for (const who of [ME, ADMIN]) {
      vi.unstubAllGlobals();
      mockApi({ 'GET /me': () => jsonResponse(who), 'GET /recipes': () => jsonResponse({ items: [] }) });
      renderApp('/');
      expect(await screen.findByRole('link', { name: 'Recetas' })).toHaveAttribute('href', '/admin/recetas');
    }
  });
});

describe('Asistente: crear receta', () => {
  it('3 fuentes y 2 cruces encadenados: el JSON enviado refleja lo cargado', async () => {
    const sent: RecipeDefinition[] = [];
    const m = mockApi({
      'GET /me': () => jsonResponse(ADMIN),
      'POST /admin/recipes/validate': ok,
      'POST /admin/recipes': ({ init }) => { sent.push(body(init).definition); return jsonResponse(view(body(init).definition), 201); },
      'PUT /admin/recipes/mi_proceso/versions/1': ({ init }) => { sent.push(body(init).definition); return jsonResponse(view(body(init).definition, { definition_sha256: `sha-${sent.length}` })); },
    });
    const u = userEvent.setup();
    renderApp('/admin/recetas/nueva');
    await u.type(await screen.findByLabelText(/Nombre del proceso/), 'Mi proceso');
    await u.type(screen.getByLabelText(/Descripción en una frase/), 'Cruza tres archivos.');
    expect(screen.getByLabelText('Identificador')).toHaveValue('mi_proceso');
    expect(screen.getByTestId('next-button')).toHaveAttribute('aria-disabled', 'true'); // falta el redondeo: sin valor por defecto
    await u.click(screen.getByRole('radio', { name: /La mitad hacia arriba/ }));
    await u.click(screen.getByTestId('next-button'));
    expect(await screen.findByRole('heading', { name: /Paso 2 de 5/ })).toHaveFocus();
    expect(m.calls.some((c) => c.method === 'POST' && c.path === '/admin/recipes')).toBe(true);

    for (const [i, [label, sheet]] of [['Ventas', 'Ventas'], ['Turnos', 'Turnos'], ['Sucursales', 'Sucursales']].entries()) {
      await u.click(screen.getByTestId('add-source'));
      const card = screen.getByTestId(`source-card-${i}`);
      await u.type(within(card).getByLabelText(/Nombre visible para el operador/), label as string);
      await u.type(within(card).getByLabelText(/Hoja del Excel/), sheet as string);
      await u.type(within(card).getByLabelText(/Fila donde están los títulos/), '1');
      await u.click(within(card).getByTestId(`add-column-${i}`));
      const row = within(card).getByTestId(`col-${i}-0`);
      await u.type(within(row).getByRole('textbox'), 'Operación');
      await u.selectOptions(within(row).getByRole('combobox'), 'string');
    }
    await u.click(screen.getByTestId('go-step-3'));
    // PUT con If-Match del hash vigente
    const put = m.calls.find((c) => c.method === 'PUT');
    expect((put?.init.headers as Record<string, string>)['If-Match']).toBe('sha-a');

    async function addJoin(i: number, name: string, left: string, right: string) {
      await u.click(screen.getByTestId('add-step'));
      await u.click(screen.getByTestId('add-join'));
      await u.type(screen.getByLabelText(/Nombre del paso/), name);
      await u.selectOptions(screen.getByLabelText(/Datos principales/), left);
      await u.selectOptions(screen.getByLabelText(/Buscar los datos en/), right);
      await u.click(within(screen.getByRole('group', { name: /Con qué columnas se reconocen/i })).getByRole('checkbox', { name: /Operación/ }));
      await u.click(within(screen.getByRole('group', { name: /que no encuentran pareja/ })).getAllByRole('radio')[0]!);
      await u.click(within(screen.getByRole('group', { name: /Cuántas filas/ })).getAllByRole('radio')[0]!);
      await u.click(within(screen.getByRole('group', { name: /no encuentra pareja\?/ })).getAllByRole('radio')[0]!);
      await u.click(within(screen.getByRole('group', { name: /repetida/ })).getAllByRole('radio')[0]!);
      await u.click(screen.getByTestId(`report-${i}`));
      await u.click(screen.getByTestId(`edit-step-${i}`)); // cerrar
    }
    await addJoin(0, 'Cruce con turnos', 'ventas', 'turnos');
    await addJoin(1, 'Cruce con sucursales', 'cruce_con_turnos', 'sucursales');
    await u.selectOptions(screen.getByLabelText(/Fuente cuyas filas se cuentan/), 'ventas');
    expect(screen.getByTestId('flow')).toHaveTextContent('Paso 2: Cruce con sucursales (Cruzar). Entradas: Cruce con turnos + Sucursales');
    await u.click(screen.getByTestId('save-button'));
    await waitFor(() => expect(screen.getByTestId('save-status')).toHaveTextContent('Guardado a las'));

    const last = sent[sent.length - 1] as RecipeDefinition;
    expect(last.inputs.map((i) => i.label)).toEqual(['Ventas', 'Turnos', 'Sucursales']);
    expect(last.inputs[0]).toMatchObject({ id: 'ventas', sheet: 'Ventas', header_row: 1, columns: [{ name: 'operacion', header: 'Operación', type: 'string' }] });
    expect(last.numeric).toEqual({ rounding: 'half_up' });
    expect(last.steps).toEqual([
      { id: 'cruce_con_turnos', op: 'join', label: 'Cruce con turnos', left: 'ventas', right: 'turnos', on: ['operacion'], how: 'left', cardinality: 'N:1', on_unmatched: 'report', on_duplicate_key: 'report' },
      { id: 'cruce_con_sucursales', op: 'join', label: 'Cruce con sucursales', left: 'cruce_con_turnos', right: 'sucursales', on: ['operacion'], how: 'left', cardinality: 'N:1', on_unmatched: 'report', on_duplicate_key: 'report' },
    ]);
    expect(last.summary).toEqual({ processed_input: 'ventas', match_steps: ['cruce_con_turnos', 'cruce_con_sucursales'] });
  }, 30000);
});

describe('Asistente: validación y bloqueos', () => {
  it('Cruzar sin elegir las políticas bloquea «Siguiente» con el motivo', async () => {
    const def = clone(FULL);
    const j = def.steps[0] as Record<string, unknown>;
    for (const k of ['how', 'cardinality', 'on_unmatched', 'on_duplicate_key']) delete j[k];
    mockApi({ 'GET /me': () => jsonResponse(ADMIN), 'GET /admin/recipes/mi_proceso/versions/1': () => jsonResponse(view(def)), 'POST /admin/recipes/validate': ok });
    const u = userEvent.setup();
    renderApp('/admin/recetas/mi_proceso/versiones/1/editar');
    await screen.findByTestId('step-title');
    await u.click(screen.getByTestId('go-step-3'));
    const next = screen.getByTestId('next-button');
    expect(next).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByTestId('next-reason')).toHaveTextContent('Falta elegir qué hacer con las filas sin pareja en “Cruce con turnos”.');
    await u.click(next);
    expect(screen.getByTestId('step-title')).toHaveTextContent('Paso 3 de 5');
    expect(screen.getByTestId('error-summary-step')).toHaveTextContent('Falta elegir qué hacer con las filas sin pareja');
  });

  it('el error de validación aparece junto al campo recién al tocarlo o intentar avanzar', async () => {
    const msg = 'Ya hay otra fuente con el nombre “Ventas”.';
    const v = view(FULL, { validation: { valid: false, errors: [{ path: 'inputs.0.label', code: 'dup', message_es: msg }] } });
    mockApi({ 'GET /me': () => jsonResponse(ADMIN), 'GET /admin/recipes/mi_proceso/versions/1': () => jsonResponse(v), 'POST /admin/recipes/validate': () => jsonResponse(v.validation) });
    const u = userEvent.setup();
    renderApp('/admin/recetas/mi_proceso/versiones/1/editar');
    await screen.findByTestId('step-title');
    await u.click(screen.getByTestId('go-step-2'));
    expect(screen.queryByTestId('err-inputs.0.label')).not.toBeInTheDocument(); // sin tocar: no se muestra
    await u.click(screen.getByTestId('next-button')); // bloqueado: se muestran los errores
    const err = await screen.findByTestId('err-inputs.0.label');
    expect(err).toHaveTextContent(msg);
    const field = within(screen.getByTestId('source-card-0')).getByLabelText(/Nombre visible para el operador/);
    expect(field).toHaveAttribute('aria-invalid', 'true');
    expect(field.getAttribute('aria-describedby')).toContain(err.id);
    expect(screen.getByTestId('error-summary-step')).toHaveTextContent(msg);
  });
});

describe('Asistente: guardado', () => {
  it('muestra cambios sin guardar y guarda con If-Match del hash vigente', async () => {
    const m = mockApi({
      'GET /me': () => jsonResponse(ADMIN), 'POST /admin/recipes/validate': ok,
      'GET /admin/recipes/mi_proceso/versions/1': () => jsonResponse(view(FULL)),
      'PUT /admin/recipes/mi_proceso/versions/1': ({ init }) => jsonResponse(view(body(init).definition, { definition_sha256: 'sha-b' })),
    });
    const u = userEvent.setup();
    renderApp('/admin/recetas/mi_proceso/versiones/1/editar');
    const desc = await screen.findByLabelText(/Descripción en una frase/);
    expect(screen.getByTestId('save-status')).toHaveTextContent('Sin cambios pendientes');
    await u.type(desc, ' Más texto.');
    expect(screen.getByTestId('save-status')).toHaveTextContent('Cambios sin guardar');
    const ev = new Event('beforeunload', { cancelable: true });
    window.dispatchEvent(ev);
    expect(ev.defaultPrevented).toBe(true);
    await u.click(screen.getByTestId('save-button'));
    await waitFor(() => expect(screen.getByTestId('save-status')).toHaveTextContent('Guardado a las'));
    const put = m.calls.find((c) => c.method === 'PUT');
    expect((put?.init.headers as Record<string, string>)['If-Match']).toBe('sha-a');
    expect(body(put?.init as RequestInit).definition.description).toBe('Cruza dos archivos. Más texto.');
    // el siguiente guardado usa el hash nuevo
    await u.type(desc, '!');
    await u.click(screen.getByTestId('save-button'));
    await waitFor(() => expect(m.calls.filter((c) => c.method === 'PUT')).toHaveLength(2));
    expect((m.calls.filter((c) => c.method === 'PUT')[1]?.init.headers as Record<string, string>)['If-Match']).toBe('sha-b');
  });

  it('EDIT_CONFLICT abre el diálogo y no pisa lo de la otra persona', async () => {
    const remote = clone(FULL); remote.description = 'Texto de la otra persona.';
    const m = mockApi({
      'GET /me': () => jsonResponse(ADMIN), 'POST /admin/recipes/validate': ok,
      'GET /admin/recipes/mi_proceso/versions/1': ({ }) => jsonResponse(m2.n++ === 0 ? view(FULL) : view(remote, { definition_sha256: 'sha-z' })),
      'PUT /admin/recipes/mi_proceso/versions/1': () => jsonResponse({ error: { code: 'EDIT_CONFLICT', details: [{ current_definition_sha256: 'sha-z', updated_by_display: 'María Pérez', updated_at: '2026-11-30T09:02:00-03:00' }] } }, 409),
    });
    const m2 = { n: 0 };
    const u = userEvent.setup();
    renderApp('/admin/recetas/mi_proceso/versiones/1/editar');
    await u.type(await screen.findByLabelText(/Descripción en una frase/), ' Mío.');
    await u.click(screen.getByTestId('save-button'));
    const dlg = await screen.findByRole('alertdialog');
    expect(dlg).toHaveTextContent('Alguien más modificó este borrador mientras lo editabas (María Pérez a las 09:02). Para no pisar su trabajo, no guardamos tus cambios.');
    expect(screen.queryByText(/Pisar/)).not.toBeInTheDocument();
    expect(m.calls.filter((c) => c.method === 'PUT')).toHaveLength(1);
    await u.click(screen.getByTestId('conflict-view'));
    expect(await screen.findByTestId('conflict-diff')).toHaveTextContent('Cambió en Datos generales.');
    await u.click(screen.getByTestId('conflict-adopt'));
    await waitFor(() => expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument());
    expect(screen.getByLabelText(/Descripción en una frase/)).toHaveValue('Texto de la otra persona.');
  });
});

describe('Paso 5: probar y publicar', () => {
  function setup(v: AdminVersionView, extra: Record<string, Handler> = {}) {
    return mockApi({
      'GET /me': () => jsonResponse(ADMIN), 'POST /admin/recipes/validate': ok,
      'GET /admin/recipes/mi_proceso/versions/1': () => jsonResponse(v),
      ...extra,
    });
  }
  const upload = (name: string, id: string) => ({
    upload_id: `up-${id}`, recipe_id: 'mi_proceso', recipe_version: 1, input_id: id, original_filename: name, size_bytes: 1, sha256: 'x',
    created_at: '', expires_at: '', validation: { input_id: id, status: 'valid', sheet_name: 'H', row_count: 10, period: null, issues: [] },
  });

  it('Publicar está deshabilitado sin prueba y se habilita tras una prueba exitosa del hash actual', async () => {
    const m = setup(view(FULL, { inputs: TEST_INPUTS }), {
      'POST /uploads': ({ init }) => { const f = init.body as FormData; return jsonResponse(upload((f.get('file') as File).name, f.get('input_id') as string), 201); },
      'POST /executions': () => jsonResponse({ execution_id: 'ex-t', status: 'queued', created_at: '' }, 202),
      'GET /executions/ex-t': () => jsonResponse(makeExecution('succeeded_with_warnings', {
        is_test: true, summary: { processed: 10, matched: 8, unmatched: 2, duplicates: 0, excluded: 0, joins: [{ step_id: 'cruce', label: 'Cruce con turnos', left_rows: 10, matched: 8, unmatched_left: 2, duplicates_excluded: 0 }] },
      })),
      'POST /admin/recipes/mi_proceso/versions/1/publish': () => jsonResponse(view(FULL, { status: 'published' })),
    });
    const u = userEvent.setup();
    renderApp('/admin/recetas/mi_proceso/versiones/1/editar');
    await screen.findByTestId('step-title');
    await u.click(screen.getByTestId('go-step-5'));
    const pub = screen.getByTestId('publish-button');
    expect(pub).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByTestId('publish-reason')).toHaveTextContent('Falta una prueba exitosa con esta versión.');
    await u.click(pub);
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();

    expect(screen.getByTestId('test-button')).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByTestId('test-reason')).toHaveTextContent('Falta cargar: Ventas, Turnos.');
    await u.upload(screen.getByTestId('file-input-ventas'), xlsx('v.xlsx'));
    await u.upload(screen.getByTestId('file-input-turnos'), xlsx('t.xlsx'));
    await waitFor(() => expect(screen.getByTestId('state-turnos')).toHaveTextContent('Cargado'));
    expect((m.calls.find((c) => c.path === '/uploads')?.init.body as FormData).get('mode')).toBe('test');
    await u.click(screen.getByTestId('test-button'));
    const exec = m.calls.find((c) => c.path === '/executions' && c.method === 'POST');
    expect(JSON.parse(exec?.init.body as string)).toMatchObject({ mode: 'test', recipe_id: 'mi_proceso', recipe_version: 1, uploads: { ventas: 'up-ventas', turnos: 'up-turnos' } });
    expect(await screen.findByTestId('test-status')).toHaveTextContent('Prueba terminada con observaciones');
    expect(screen.getByTestId('join-line-cruce')).toHaveTextContent('Cruce con turnos: 8 emparejadas, 2 sin coincidencia');
    await waitFor(() => expect(screen.getByTestId('publish-button')).not.toHaveAttribute('aria-disabled'));
    expect(screen.getByTestId('publish-reason')).toHaveTextContent('Podés publicar');
    await u.click(screen.getByTestId('publish-button'));
    expect(screen.getByRole('alertdialog')).toHaveTextContent('la validación del sector sobre el resultado sigue pendiente');
    await u.click(screen.getByTestId('confirm-yes'));
    expect(await screen.findByTestId('published')).toHaveTextContent('Versión v1 publicada');
  }, 20000);

  it('una prueba de una versión anterior de los cambios no habilita Publicar', async () => {
    setup(view(FULL, { last_test: { execution_id: 'ex-old', status: 'succeeded', finished_at: null, matches_current_definition: false } }), {
      'GET /executions/ex-old': () => jsonResponse(makeExecution('succeeded', { is_test: true })),
    });
    const u = userEvent.setup();
    renderApp('/admin/recetas/mi_proceso/versiones/1/editar');
    await screen.findByTestId('step-title');
    await u.click(screen.getByTestId('go-step-5'));
    expect(await screen.findByTestId('test-stale')).toHaveTextContent('Prueba de una versión anterior');
    expect(screen.getByTestId('publish-button')).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByTestId('publish-reason')).toHaveTextContent('Falta una prueba exitosa');
  });

  it('una prueba exitosa del hash actual que ya existe en el servidor habilita Publicar', async () => {
    setup(view(FULL, { last_test: { execution_id: 'ex-ok', status: 'succeeded', finished_at: null, matches_current_definition: true } }), {
      'GET /executions/ex-ok': () => jsonResponse(makeExecution('succeeded', { is_test: true })),
    });
    const u = userEvent.setup();
    renderApp('/admin/recetas/mi_proceso/versiones/1/editar');
    await screen.findByTestId('step-title');
    await u.click(screen.getByTestId('go-step-5'));
    await waitFor(() => expect(screen.getByTestId('publish-button')).not.toHaveAttribute('aria-disabled'));
    expect(screen.getByTestId('publish-button')).toHaveClass('primary');
    expect(screen.getByTestId('publish-reason')).toHaveTextContent('La prueba de esta versión está lista. Podés publicar.');
  });

  it('con errores de validación el motivo es el primero del orden y Publicar queda deshabilitado', async () => {
    const v = view(FULL, { validation: { valid: false, errors: [{ path: 'steps.0.left', code: 'x', message_es: 'El paso usa algo que no existe.' }] } });
    setup(v);
    const u = userEvent.setup();
    renderApp('/admin/recetas/mi_proceso/versiones/1/editar');
    await screen.findByTestId('step-title');
    await u.click(screen.getByTestId('go-step-5'));
    expect(screen.getByTestId('publish-button')).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByTestId('publish-reason')).toHaveTextContent('Corregí el error de arriba para poder publicar.');
    expect(screen.getByTestId('validation-state')).toHaveTextContent('1 error para corregir');
  });
});

function clone<T>(v: T): T { return JSON.parse(JSON.stringify(v)) as T; }

describe('Correcciones de QA', () => {
  it('H1: un borrador copiado de la receta de ejemplo (columnas sin header) abre sin errores falsos y publica tras la prueba', async () => {
    const seed = JSON.parse(seedRaw) as RecipeDefinition;
    mockApi({
      'GET /me': () => jsonResponse(ADMIN), 'POST /admin/recipes/validate': ok,
      'GET /admin/recipes/demo_consolidado/versions/2': () => jsonResponse(view(seed, { version: 2, last_test: { execution_id: 'ex-ok', status: 'succeeded', finished_at: null, matches_current_definition: true } })),
      'GET /executions/ex-ok': () => jsonResponse(makeExecution('succeeded', { is_test: true })),
    });
    const u = userEvent.setup();
    renderApp('/admin/recetas/demo_consolidado/versiones/2/editar');
    await screen.findByTestId('step-title');
    expect(screen.getByTestId('next-button')).not.toHaveAttribute('aria-disabled', 'true');
    await u.click(screen.getByTestId('go-step-5'));
    expect(screen.getByTestId('validation-state')).toHaveTextContent('La receta es válida');
    await waitFor(() => expect(screen.getByTestId('publish-button')).not.toHaveAttribute('aria-disabled'));
  });

  it('H2: al cambiar el hash se vacía la zona de prueba con aviso', async () => {
    const up = (name: string, id: string) => ({
      upload_id: `up-${id}`, recipe_id: 'mi_proceso', recipe_version: 1, input_id: id, original_filename: name, size_bytes: 1, sha256: 'x',
      created_at: '', expires_at: '', validation: { input_id: id, status: 'valid', sheet_name: 'H', row_count: 10, period: null, issues: [] },
    });
    let sha = 'sha-a';
    mockApi({
      'GET /me': () => jsonResponse(ADMIN), 'POST /admin/recipes/validate': ok,
      'GET /admin/recipes/mi_proceso/versions/1': () => jsonResponse(view(FULL, { inputs: TEST_INPUTS, definition_sha256: sha })),
      'PUT /admin/recipes/mi_proceso/versions/1': ({ init }) => { sha = 'sha-b'; return jsonResponse(view(body(init).definition, { inputs: TEST_INPUTS, definition_sha256: 'sha-b' })); },
      'POST /uploads': ({ init }) => { const f = init.body as FormData; return jsonResponse(up((f.get('file') as File).name, f.get('input_id') as string), 201); },
    });
    const u = userEvent.setup();
    renderApp('/admin/recetas/mi_proceso/versiones/1/editar');
    await u.click(await screen.findByTestId('go-step-5'));
    await u.upload(screen.getByTestId('file-input-ventas'), xlsx('v.xlsx'));
    await waitFor(() => expect(screen.getByTestId('state-ventas')).toHaveTextContent('Cargado'));
    await u.click(screen.getByTestId('go-step-1'));
    await u.type(screen.getByLabelText(/Descripción en una frase/), ' x');
    await u.click(screen.getByTestId('go-step-5')); // guarda: cambia el hash
    expect(await screen.findByTestId('test-reset')).toHaveTextContent('Cambiaste la receta: volvé a cargar los archivos de prueba');
    expect(screen.getByTestId('state-ventas')).toHaveTextContent('Falta cargar');
  });

  it('H5: con errores del servidor en otros pasos, el paso 3 no dice «Sin errores» y ubica los suyos', async () => {
    const v = view(FULL, { validation: { valid: false, errors: [
      { path: 'outputs.sheets.0.columns.0.source', code: 'x', message_es: 'Falta completar la salida.' },
      { path: 'steps.0.right', code: 'y', message_es: 'El paso «Cruce con turnos» no encuentra “Turnos”.' },
    ] } });
    mockApi({ 'GET /me': () => jsonResponse(ADMIN), 'GET /admin/recipes/mi_proceso/versions/1': () => jsonResponse(v), 'POST /admin/recipes/validate': () => jsonResponse(v.validation) });
    const u = userEvent.setup();
    renderApp('/admin/recetas/mi_proceso/versiones/1/editar');
    await screen.findByTestId('step-title');
    await u.click(screen.getByTestId('go-step-3'));
    expect(screen.getByTestId('partial-note')).toHaveTextContent('La validación completa estará disponible cuando completes los pasos siguientes.');
    expect(screen.getByTestId('step-0')).not.toHaveTextContent('Sin errores');
    await u.click(screen.getByTestId('next-button')); // bloqueado por el error del paso: se listan
    expect(await screen.findByTestId('step-errors-0')).toHaveTextContent('no encuentra “Turnos”');
  });
});
