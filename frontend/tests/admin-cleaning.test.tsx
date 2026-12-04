import seedRaw from '../../recipes/examples/demo_consolidado.json?raw';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { AdminVersionView } from '../src/api/adminTypes';
import type { JoinKey, RecipeDefinition } from '../src/api/recipeDefinition';
import { editorConfig } from '../src/features/admin/useEditor';
import { keyCompare, keyLeft, keyRight, makeKey, orderError, schemaMap } from '../src/features/admin/model';
import { clearAllDrafts } from '../src/lib/drafts';
import { ME, jsonResponse, mockApi, renderApp } from './helpers';

const ADMIN = { ...ME, username: 'admin_demo', display_name: 'Administrador Demo', role: 'admin' as const };
const view = (def: RecipeDefinition): AdminVersionView => ({
  recipe_id: def.recipe_id, version: def.version, status: 'draft', source: 'admin', display_name: def.display_name,
  definition: def, definition_sha256: 'sha-a', created_by: { user_id: 'u9', display_name: 'María Pérez' },
  created_at: '2026-11-30T09:00:00-03:00', updated_at: '2026-11-30T09:02:00-03:00', published_at: null, published_by: null,
  validation: { valid: true, errors: [] }, last_test: null, can_publish: false, inputs: null,
});
const col = (name: string, header: string, type: 'string' | 'integer' = 'string') => ({ name, header, type, required: true, allow_null: false });
const src = (id: string, label: string, cols: ReturnType<typeof col>[]) => ({
  id, label, help: 'Ayuda', required: true, formats: ['xlsx'] as ['xlsx'], sheet: label, header_row: 1, columns: cols,
});
const POLICIES = { how: 'left', cardinality: 'N:1', on_unmatched: 'report', on_duplicate_key: 'report' } as const;

function base(steps: RecipeDefinition['steps']): RecipeDefinition {
  return {
    schema_version: '1.0', recipe_id: 'mi_proceso', version: 1, display_name: 'Mi proceso', description: 'Cruza dos archivos.',
    functional_validation: { status: 'pending', note: 'PENDIENTE_VALIDACIÓN_FUNCIONAL' }, numeric: { rounding: 'half_up' },
    inputs: [
      src('ventas', 'Ventas', [col('documento', 'Documento'), col('importe', 'Importe', 'integer')]),
      src('bajas', 'Bajas', [col('nro_doc', 'Nro. documento'), col('codigo', 'Código', 'integer'), col('motivo', 'Motivo')]),
    ],
    steps,
    outputs: { file_basename: 'mi_reporte', null_label: '', sheets: [{ dataset: 'ventas', sheet_name: 'Resumen', columns: [{ source: 'documento', header: 'Documento' }] }] },
    summary: { processed_input: 'ventas' },
  };
}
const emptyJoin = (): RecipeDefinition['steps'][number] => ({ id: 'cruce', op: 'join', label: 'Cruce con bajas', left: 'ventas', right: 'bajas', on: [], ...POLICIES });

let sent: RecipeDefinition[] = [];
function setup(def: RecipeDefinition) {
  sent = [];
  mockApi({
    'GET /me': () => jsonResponse(ADMIN),
    'GET /admin/recipes/mi_proceso/versions/1': () => jsonResponse(view(def)),
    'GET /admin/recipes/demo_consolidado/versions/2': () => jsonResponse(view(def)),
    'POST /admin/recipes/validate': () => jsonResponse({ valid: true, errors: [] }),
    'PUT /admin/recipes/mi_proceso/versions/1': ({ init }) => { const d = (JSON.parse(init.body as string) as { definition: RecipeDefinition }).definition; sent.push(d); return jsonResponse(view(d)); },
    'PUT /admin/recipes/demo_consolidado/versions/2': ({ init }) => { const d = (JSON.parse(init.body as string) as { definition: RecipeDefinition }).definition; sent.push(d); return jsonResponse(view(d)); },
  });
}
async function openStep3(u: ReturnType<typeof userEvent.setup>, id = 'mi_proceso', v = 1) {
  renderApp(`/admin/recetas/${id}/versiones/${v}/editar`);
  await screen.findByTestId('step-title');
  await u.click(screen.getByTestId('go-step-3'));
}
async function save(u: ReturnType<typeof userEvent.setup>) {
  await u.click(screen.getByTestId('save-button'));
  await waitFor(() => expect(screen.getByTestId('save-status')).toHaveTextContent('Guardado a las'));
}

beforeEach(() => { editorConfig.validateDebounceMs = 2; clearAllDrafts(); });
afterEach(() => vi.unstubAllGlobals());

describe('Cruzar con pares de columnas', () => {
  it('columnas de nombres distintos generan on [{left,right}]', async () => {
    setup(base([emptyJoin()]));
    const u = userEvent.setup();
    await openStep3(u);
    await u.click(screen.getByTestId('edit-step-0'));
    await u.click(screen.getByTestId('add-key-0'));
    const key = screen.getByTestId('key-0-0');
    await u.selectOptions(within(key).getByLabelText(/Columna en Ventas/), 'documento');
    await u.selectOptions(within(key).getByLabelText(/Columna en Bajas/), 'nro_doc');
    await save(u);
    expect((sent.at(-1)!.steps[0] as { on: JoinKey[] }).on).toEqual([{ left: 'documento', right: 'nro_doc' }]);
  });

  it('«Limpiar las claves del cruce» con quitar caracteres «-» y limpieza aplicada al resultado', async () => {
    setup(base([emptyJoin()]));
    const u = userEvent.setup();
    await openStep3(u);
    await u.click(screen.getByTestId('edit-step-0'));
    await u.click(screen.getByTestId('add-key-0'));
    const key = screen.getByTestId('key-0-0');
    await u.selectOptions(within(key).getByLabelText(/Columna en Ventas/), 'documento');
    await u.selectOptions(within(key).getByLabelText(/Columna en Bajas/), 'nro_doc');
    await u.click(within(key).getByRole('button', { name: /Limpiar las claves del cruce/ }));
    expect(key).toHaveTextContent('Para ver los valores limpios en el reporte');
    await u.click(within(key).getByRole('button', { name: 'Agregar: Quitar caracteres' }));
    expect(key).toHaveTextContent('escribí los caracteres a quitar, por ejemplo - . /');
    await u.type(within(key).getByLabelText(/Caracteres a quitar/), '-');
    expect(within(key).getByRole('checkbox', { name: 'Aplicar también la limpieza al resultado' })).toBeChecked();
    await u.type(within(key).getByLabelText('Probá con un ejemplo'), '20-123');
    expect(within(key).getByTestId('cleaning-preview')).toHaveTextContent('Antes: “20-123” → Después: “20123”');
    await save(u);
    expect((sent.at(-1)!.steps[0] as { on: JoinKey[] }).on).toEqual([{ left: 'documento', right: 'nro_doc', compare: [{ fn: 'remove_chars', chars: '-' }], apply_to_result: true }]);
  });

  it('una receta existente conserva la comparación original y permite elegir valores limpios en el resultado', async () => {
    const j = { ...emptyJoin(), on: [{ left: 'documento', right: 'nro_doc', compare: [{ fn: 'remove_chars', chars: '-' }] }] } as RecipeDefinition['steps'][number];
    setup(base([j]));
    const u = userEvent.setup(); await openStep3(u);
    await u.click(screen.getByTestId('edit-step-0'));
    const key = screen.getByTestId('key-0-0');
    const result = within(key).getByRole('checkbox', { name: 'Aplicar también la limpieza al resultado' });
    expect(result).not.toBeChecked();
    expect(within(key).getByRole('checkbox', { name: 'Quitar guiones' })).toBeChecked();
    expect(within(key).queryByRole('button', { name: 'Quitar guiones' })).not.toBeInTheDocument();
    expect(within(key).queryByRole('button', { name: 'Todo en MAYÚSCULAS' })).not.toBeInTheDocument();
    await u.click(result);
    await u.selectOptions(within(key).getByLabelText(/Columna en Ventas/), 'documento');
    await save(u);
    expect((sent.at(-1)!.steps[0] as { on: JoinKey[] }).on).toEqual([{ left: 'documento', right: 'nro_doc', compare: [{ fn: 'remove_chars', chars: '-' }], apply_to_result: true }]);
    await u.click(result);
    await save(u);
    expect((sent.at(-1)!.steps[0] as { on: JoinKey[] }).on).toEqual(j.op === 'join' ? j.on : []);
    await u.click(result);
    await u.click(within(key).getByRole('checkbox', { name: 'Quitar guiones' }));
    await save(u);
    expect((sent.at(-1)!.steps[0] as { on: JoinKey[] }).on).toEqual([{ left: 'documento', right: 'nro_doc' }]);
  });

  it('los tipos incompatibles no aparecen como opción', async () => {
    setup(base([emptyJoin()]));
    const u = userEvent.setup();
    await openStep3(u);
    await u.click(screen.getByTestId('edit-step-0'));
    await u.click(screen.getByTestId('add-key-0'));
    const key = screen.getByTestId('key-0-0');
    await u.selectOptions(within(key).getByLabelText(/Columna en Ventas/), 'importe'); // entero
    const right = within(key).getByLabelText(/Columna en Bajas/);
    expect(within(right).getAllByRole('option').map((o) => o.textContent)).toEqual(['Elegí una opción', 'Código (número entero)']);
    expect(within(key).queryByRole('button', { name: /Limpiar las claves del cruce/ })).not.toBeInTheDocument();
  });

  it('el atajo «mismo nombre» y las claves con el mismo nombre se guardan como texto (compatibilidad)', () => {
    expect(makeKey('operacion', 'operacion')).toBe('operacion');
    expect(makeKey('a', 'b')).toEqual({ left: 'a', right: 'b' });
    expect(makeKey('a', 'a', [{ fn: 'remove_chars', chars: '-' }])).toEqual({ left: 'a', right: 'a', compare: [{ fn: 'remove_chars', chars: '-' }] });
    expect([keyLeft('x'), keyRight('x'), keyCompare('x')]).toEqual(['x', 'x', undefined]);
  });

  it('puede incluir la columna clave de la derecha en el resultado (right_columns)', async () => {
    const j = { ...emptyJoin(), on: [{ left: 'documento', right: 'nro_doc' }] } as RecipeDefinition['steps'][number];
    setup(base([j]));
    const u = userEvent.setup();
    await openStep3(u);
    await u.click(screen.getByTestId('edit-step-0'));
    await u.click(screen.getByLabelText(/Incluir también «Nro. documento» de Bajas/));
    await save(u);
    expect((sent.at(-1)!.steps[0] as { right_columns: string[] }).right_columns).toEqual(['codigo', 'motivo', 'nro_doc']);
  });
});

describe('Limpiar valores', () => {
  const norm = { id: 'limpia', op: 'normalize', label: 'Limpiar documentos', input: 'ventas', columns: { documento: ['trim'] }, into: { documento: 'documento_limpia' } } as RecipeDefinition['steps'][number];
  const join = { ...emptyJoin(), left: 'limpia', on: [{ left: 'documento_limpia', right: 'nro_doc' }] } as RecipeDefinition['steps'][number];

  it('antes y después de un cruce: la columna nueva (into) se ofrece y el orden respeta dependencias', async () => {
    const def = base([norm, join]);
    setup(def);
    const u = userEvent.setup();
    await openStep3(u);
    // paso nuevo DESPUÉS del cruce
    await u.click(screen.getByTestId('add-step'));
    await u.click(screen.getByTestId('add-normalize'));
    const f = screen.getByTestId('step-2');
    await u.selectOptions(within(f).getByLabelText(/Qué usa como entrada/), 'cruce');
    const cols = within(f).getByRole('group', { name: /Columnas de texto a limpiar/ });
    expect(within(cols).getAllByRole('checkbox').map((c) => c.parentElement?.textContent?.trim())).toEqual(expect.arrayContaining(['Documento (documento)', 'Motivo (motivo)']));
    expect(within(cols).queryByLabelText(/Importe/)).not.toBeInTheDocument(); // no es texto
    await u.click(within(cols).getByLabelText(/Motivo/));
    await u.click(within(f).getByLabelText('Quitar todos los espacios'));
    await u.click(within(f).getByTestId('into-2'));
    expect(within(f).getByLabelText(/Nombre de la columna nueva para «Motivo»/)).toHaveValue('motivo_limpia');
    await u.type(within(f).getByLabelText(/Nombre del paso/), 'Limpiar motivos');
    await u.click(within(f).getByLabelText(/Nombre del paso/)); // blur
    await save(u);
    const steps = sent.at(-1)!.steps;
    expect(steps[2]).toMatchObject({ op: 'normalize', input: 'cruce', columns: { motivo: ['remove_spaces'] }, into: { motivo: 'motivo_limpia' } });
    // el paso «antes del cruce» sigue intacto
    expect(steps[0]).toEqual(norm);
  });

  it('el modelo propaga into y bloquea mover el cruce antes de su limpieza', () => {
    const def = base([norm, join]);
    const sm = schemaMap(def);
    expect(sm.get('limpia')!.map((c) => c.name)).toEqual(['documento', 'importe', 'documento_limpia']);
    expect(sm.get('cruce')!.map((c) => c.name)).toContain('documento_limpia');
    expect(sm.get('cruce')!.map((c) => c.name)).not.toContain('nro_doc'); // clave derecha: no se agrega por defecto
    expect(orderError([join, norm])).toContain('tiene que ir antes');
    expect(orderError([norm, join])).toBeNull();
  });
});

describe('Editor de limpiezas', () => {
  it('agrega, ordena, parametriza y muestra el antes → después', async () => {
    setup(base([{ id: 'limpia', op: 'normalize', label: 'Limpiar', input: 'ventas', columns: { documento: [] } } as RecipeDefinition['steps'][number]]));
    const u = userEvent.setup();
    await openStep3(u);
    await u.click(screen.getByTestId('edit-step-0'));
    const f = screen.getByTestId('step-0');
    expect(within(f).getByTestId('cleaning-empty')).toBeInTheDocument();
    await u.click(within(f).getByLabelText('Quitar todos los espacios'));
    await u.click(within(f).getByRole('button', { name: 'Agregar: Completar a la izquierda' }));
    expect(within(f).getByTestId('cleaning-1')).toHaveTextContent('Completar a la izquierda');
    expect(within(f).getByRole('alert')).toHaveTextContent('indicá el largo final');
    await u.type(within(f).getByLabelText(/^Largo/), '6');
    await u.type(within(f).getByLabelText('Probá con un ejemplo'), '1 2 3');
    expect(within(f).getByTestId('cleaning-preview')).toHaveTextContent('Después: “000123”');
    // subir la segunda: ahora rellena antes de quitar espacios → “1 2 3” (5) se completa a 6 y luego se quitan espacios
    await u.click(within(f).getByRole('button', { name: /Subir la limpieza “n.º 2”/ }));
    expect(within(f).getByTestId('cleaning-0')).toHaveTextContent('Completar a la izquierda');
    expect(within(f).getByTestId('cleaning-preview')).toHaveTextContent('Después: “0123”');
    await u.click(within(f).getByRole('button', { name: /Quitar la limpieza “n.º 1”/ }));
    expect(within(f).getByTestId('cleaning-preview')).toHaveTextContent('Después: “123”');
  });
});

describe('Limpiezas por columna y zona de prueba', () => {
  it('U1: cada columna puede tener su propia lista de limpiezas', async () => {
    const st = { id: 'limpia', op: 'normalize', label: 'Limpiar', input: 'bajas', columns: { nro_doc: ['trim'], motivo: ['trim'] } } as RecipeDefinition['steps'][number];
    setup(base([st]));
    const u = userEvent.setup();
    await openStep3(u);
    await u.click(screen.getByTestId('edit-step-0'));
    const f = screen.getByTestId('step-0');
    expect(within(f).getByLabelText('Usar las mismas limpiezas para todas las columnas')).toBeChecked();
    await u.click(within(f).getByLabelText('Usar las mismas limpiezas para todas las columnas'));
    const motivo = within(f).getByRole('group', { name: /Limpiezas de «Motivo»/ });
    await u.click(within(motivo).getByLabelText('Pasar a mayúsculas'));
    await save(u);
    expect((sent.at(-1)!.steps[0] as { columns: Record<string, unknown> }).columns).toEqual({ nro_doc: ['trim'], motivo: ['trim', 'upper'] });
  });

  it('U2: celdas vacías no permitidas en la prueba sugieren «Puede estar vacía» y llevan a Fuentes', async () => {
    const def = base([emptyJoin()]);
    const up = {
      upload_id: 'up-1', recipe_id: 'mi_proceso', recipe_version: 1, input_id: 'ventas', original_filename: 'v.xlsx', size_bytes: 1, sha256: 'x', created_at: '', expires_at: '',
      validation: { input_id: 'ventas', status: 'invalid', sheet_name: 'Ventas', row_count: 3, period: null, issues: [
        { code: 'INVALID_VALUES', severity: 'blocking', input_id: 'ventas', step_id: null, column: 'documento', row_ref: null, count: 2, params: { reason: 'null_not_allowed' } }] },
    };
    mockApi({
      'GET /me': () => jsonResponse(ADMIN),
      'GET /admin/recipes/mi_proceso/versions/1': () => jsonResponse({ ...view(def), inputs: [{ input_id: 'ventas', label: 'Ventas', help: 'a', required: true, formats: ['xlsx'], accept: '.xlsx', max_size_bytes: 1e7 }] }),
      'POST /admin/recipes/validate': () => jsonResponse({ valid: true, errors: [] }),
      'POST /uploads': () => jsonResponse(up, 201),
    });
    const u = userEvent.setup();
    renderApp('/admin/recetas/mi_proceso/versiones/1/editar');
    await u.click(await screen.findByTestId('go-step-5'));
    await u.upload(screen.getByTestId('file-input-ventas'), new File(['x'], 'v.xlsx'));
    const hint = await screen.findByTestId('null-hint-ventas');
    expect(hint).toHaveTextContent('marcá «Puede estar vacía» en el paso Fuentes');
    await u.click(within(hint).getByRole('button', { name: /Ir a Fuentes/ }));
    expect(await screen.findByTestId('add-source')).toBeInTheDocument();
  });
});

describe('Recetas existentes', () => {
  it('la receta de ejemplo se carga y se guarda sin pérdida (solo cambia lo editado)', async () => {
    const seed = { ...(JSON.parse(seedRaw) as RecipeDefinition), version: 2 };
    setup(JSON.parse(JSON.stringify(seed)) as RecipeDefinition);
    const u = userEvent.setup();
    renderApp('/admin/recetas/demo_consolidado/versiones/2/editar');
    await screen.findByTestId('step-title');
    await u.type(screen.getByLabelText(/Descripción en una frase/), ' ');
    await save(u);
    expect(sent.at(-1)).toEqual({ ...seed, description: `${seed.description} ` });
  });
  it('las claves en texto y las limpiezas en texto no se transforman', () => {
    const seed = JSON.parse(seedRaw) as RecipeDefinition;
    for (const s of seed.steps) if (s.op === 'join') expect(s.on.map((k) => makeKey(keyLeft(k), keyRight(k), keyCompare(k)))).toEqual(s.on);
  });
});
