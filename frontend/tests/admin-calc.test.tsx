import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import type { AdminVersionView } from '../src/api/adminTypes';
import type { RecipeDefinition } from '../src/api/recipeDefinition';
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
const calc = (input: string): RecipeDefinition['steps'][number] => ({ id: 'calc', op: 'calculate', input, column: 'total', type: 'integer' } as never);

describe('Calcular: operando columna', () => {
  it('permite elegir una columna numérica y la multiplica por un valor fijo', async () => {
    const u = userEvent.setup();
    setup(base([calc('ventas')]));
    await openStep3(u);
    await u.click(screen.getByRole('button', { name: /Editar/ }));
    await u.selectOptions(screen.getByLabelText(/Primer dato: tipo/), 'column');
    await u.selectOptions(screen.getByLabelText(/Primer dato: columna/), 'importe');
    expect((screen.getByLabelText(/Primer dato: columna/) as HTMLSelectElement).value).toBe('importe');
    await u.selectOptions(screen.getByLabelText(/Operación/), 'mul');
    await u.selectOptions(screen.getByLabelText(/Segundo dato: tipo/), 'value');
    await u.type(screen.getByLabelText(/Segundo dato: valor/), '2');
    expect((screen.getByLabelText(/Primer dato: columna/) as HTMLSelectElement).value).toBe('importe');
    expect(screen.queryByTestId('calc-no-numeric-0-a')).toBeNull();
  });

  it('explica por qué no hay columnas cuando la entrada no tiene columnas numéricas', async () => {
    const u = userEvent.setup();
    const def = base([calc('ventas')]);
    def.inputs[0]!.columns = def.inputs[0]!.columns.map((c) => ({ ...c, type: 'string' as const }));
    setup(def);
    await openStep3(u);
    await u.click(screen.getByRole('button', { name: /Editar/ }));
    await u.selectOptions(screen.getByLabelText(/Primer dato: tipo/), 'column');
    expect(screen.getByTestId('calc-no-numeric-0-a')).toHaveTextContent('revisá el tipo de cada columna en el paso Fuentes');
  });
});
