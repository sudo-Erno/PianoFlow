import consumoRaw from '../../recipes/examples/estadisticas_consumo.json?raw';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { AdminVersionView } from '../src/api/adminTypes';
import type { RecipeDefinition } from '../src/api/recipeDefinition';
import { editorConfig } from '../src/features/admin/useEditor';
import { localIssues, schemaMap } from '../src/features/admin/model';
import { clearAllDrafts } from '../src/lib/drafts';
import { ME, jsonResponse, mockApi, renderApp } from './helpers';

const ADMIN = { ...ME, username: 'admin_demo', display_name: 'Administrador Demo', role: 'admin' as const };
const view = (def: RecipeDefinition): AdminVersionView => ({
  recipe_id: def.recipe_id, version: def.version, status: 'draft', source: 'admin', display_name: def.display_name,
  definition: def, definition_sha256: 'sha-a', created_by: { user_id: 'u9', display_name: 'María Pérez' },
  created_at: '2026-11-30T09:00:00-03:00', updated_at: '2026-11-30T09:02:00-03:00', published_at: null, published_by: null,
  validation: { valid: true, errors: [] }, last_test: null, can_publish: false, inputs: null,
});
const col = (name: string, header: string, type: 'string' | 'integer' | 'date' = 'string') => ({ name, header, type, required: true, allow_null: false });
const src = (id: string, label: string, cols: ReturnType<typeof col>[]) => ({
  id, label, help: 'Ayuda', required: true, formats: ['xlsx'] as ['xlsx'], sheet: label, header_row: 1, columns: cols,
});
function base(steps: RecipeDefinition['steps']): RecipeDefinition {
  return {
    schema_version: '1.0', recipe_id: 'mi_proceso', version: 1, display_name: 'Mi proceso', description: 'Cruza dos archivos.',
    functional_validation: { status: 'pending', note: 'PENDIENTE_VALIDACIÓN_FUNCIONAL' }, numeric: { rounding: 'half_up' },
    inputs: [src('ventas', 'Ventas', [col('documento', 'Documento'), col('importe', 'Importe', 'integer'), col('fec_alta', 'Alta', 'date'), col('fec_baja', 'Baja', 'date')])],
    steps,
    outputs: { file_basename: 'mi_reporte', null_label: '', sheets: [{ dataset: 'ventas', sheet_name: 'Resumen', columns: [{ source: 'documento', header: 'Documento' }] }] },
    summary: { processed_input: 'ventas' },
  };
}
let sent: RecipeDefinition[] = [];
function setup(def: RecipeDefinition, id = 'mi_proceso', v = 1) {
  sent = [];
  mockApi({
    'GET /me': () => jsonResponse(ADMIN),
    [`GET /admin/recipes/${id}/versions/${v}`]: () => jsonResponse(view(def)),
    'POST /admin/recipes/validate': () => jsonResponse({ valid: true, errors: [] }),
    [`PUT /admin/recipes/${id}/versions/${v}`]: ({ init }) => { const d = (JSON.parse(init.body as string) as { definition: RecipeDefinition }).definition; sent.push(d); return jsonResponse(view(d)); },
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

describe('Agregar columna fija', () => {
  it('se agrega desde el menú y guarda value entero tipado', async () => {
    setup(base([]));
    const u = userEvent.setup();
    await openStep3(u);
    await u.click(screen.getByTestId('add-step'));
    expect(screen.getByText('Agregar «Agregar columna fija»')).toBeInTheDocument();
    await u.click(screen.getByTestId('add-constant'));
    await u.type(screen.getByLabelText(/Nombre del paso/), 'Columna auxiliar');
    await u.selectOptions(screen.getByLabelText(/Qué usa como entrada/), 'ventas');
    await u.type(screen.getByLabelText(/Nombre de la columna nueva/), 'uno');
    await u.click(screen.getByLabelText('Número entero'));
    await u.type(screen.getByLabelText(/Valor \(igual/), '1');
    await save(u);
    expect(sent.at(-1)!.steps[0]).toMatchObject({ op: 'constant', input: 'ventas', column: 'uno', type: 'integer', value: 1 });
  });
  it('decimal pide decimales y la columna nueva queda disponible', () => {
    const d = base([{ id: 'c', op: 'constant', input: 'ventas', column: 'total', type: 'string', value: 'TOTAL' }]);
    expect(schemaMap(d).get('c')!.map((c) => c.name)).toContain('total');
    const dec = base([{ id: 'c', op: 'constant', label: 'X', input: 'ventas', column: 'tasa', type: 'decimal', value: '1.50' }]);
    expect(localIssues(dec).some((i) => i.path === 'steps.0.scale')).toBe(true);
  });
});

describe('Completar vacíos', () => {
  it('elige columnas, pide valor y conserva el esquema', async () => {
    setup(base([{ id: 'f', op: 'fill_null', label: 'Ceros', input: 'ventas', values: {} }]));
    const u = userEvent.setup();
    await openStep3(u);
    await u.click(screen.getByTestId('edit-step-0'));
    await u.click(screen.getByLabelText(/Importe/));
    await u.type(screen.getByLabelText(/Valor para los vacíos de «Importe»/), '5');
    await save(u);
    expect(sent.at(-1)!.steps[0]).toMatchObject({ op: 'fill_null', values: { importe: 5 } });
    expect(schemaMap(sent.at(-1)!).get('f')!.length).toBe(4);
  });
});

describe('Filtro: comparar con otra columna', () => {
  it('permite elegir Otra columna y guarda value_column sin value', async () => {
    setup(base([{ id: 'fl', op: 'filter', label: 'Altas', input: 'ventas', match: 'all', conditions: [{ column: 'fec_alta', op: 'eq', value: '2026-01-01' }], reason: 'x' }]));
    const u = userEvent.setup();
    await openStep3(u);
    await u.click(screen.getByTestId('edit-step-0'));
    await u.click(screen.getByLabelText('Otra columna'));
    await u.selectOptions(screen.getByLabelText(/Otra columna de la condición 1/), 'fec_baja');
    await save(u);
    expect(sent.at(-1)!.steps[0]).toMatchObject({ conditions: [{ column: 'fec_alta', op: 'eq', value_column: 'fec_baja' }] });
    expect((sent.at(-1)!.steps[0] as { conditions: { value?: unknown }[] }).conditions[0]!.value).toBeUndefined();
  });
});

describe('Receta estadisticas_consumo en el editor', () => {
  it('sin errores locales y cada paso muestra su formulario', async () => {
    const seed = { ...(JSON.parse(consumoRaw) as RecipeDefinition), version: 2 };
    expect(localIssues(seed)).toEqual([]);
    setup(JSON.parse(JSON.stringify(seed)) as RecipeDefinition, seed.recipe_id, 2);
    const u = userEvent.setup();
    await openStep3(u, seed.recipe_id, 2);
    expect(screen.queryByTestId('add-menu')).toBeNull();
    for (const [ix, s] of seed.steps.entries()) {
      if (s.op === 'select' || s.op === 'rename' || s.op === 'validate') continue; // pasos avanzados: solo JSON
      await u.click(screen.getByTestId(`edit-step-${ix}`));
      const card = screen.getByTestId(`step-${ix}`);
      expect(within(card).getByLabelText(/Nombre del paso/)).toBeTruthy();
      expect(within(card).queryByText(/Este paso avanzado se edita/)).toBeNull();
      expect(within(card).queryByTestId(`step-errors-${ix}`)).toBeNull();
      await u.click(screen.getByTestId(`edit-step-${ix}`));
    }
  }, 60000);
});
