import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test, type Locator, type Page } from '@playwright/test';
import { asUser, downloadBy, readXlsx, TECH } from './helpers';
import {
  addSheet, addSource, addStep, answer, clickNext, expectNoSeriousA11y, expectStep, fillGeneral, saveDraft, setStepName,
  uploadTestFiles, type SourceSpec,
} from './wizard';

// ADR-0016 con backend real y fixtures/synthetic/demo_claves. Los esperados vienen de expected_claves.json (escrito a mano,
// independiente del motor). Todo ficticio: PENDIENTE_VALIDACION_FUNCIONAL.
const D = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../fixtures/synthetic/demo_claves');
const EXP = JSON.parse(readFileSync(path.join(D, 'expected_claves.json'), 'utf8'));
const FILES = { stock: path.join(D, 'stock.xlsx'), bajas: path.join(D, 'bajas.xlsx') };
const FMT_IMPORTE = 'Importe con miles y 2 decimales (1.234,50)';

const STOCK: SourceSpec = {
  label: 'Stock', help: 'Stock de seguros ficticio. Hoja «Stock», títulos en la fila 1.', sheet: 'Stock',
  cols: [
    { header: 'CUIL', type: 'string', nullable: true }, { header: 'Producto', type: 'string' },
    { header: 'Importe', type: 'decimal', decimals: 2, decimalSep: 'coma', thousands: '.' },
  ],
};
const BAJAS: SourceSpec = {
  label: 'Bajas', help: 'Bajas ficticias. Hoja «Bajas», títulos en la fila 1.', sheet: 'Bajas',
  cols: [{ header: 'Nro Documento', type: 'string' }, { header: 'Motivo baja', type: 'string' }],
};

async function startRecipe(page: Page, name: string) {
  await asUser(page, 'admin_demo');
  await page.goto('/admin/recetas');
  await page.getByTestId('new-recipe').click();
  await expectStep(page, 1);
  await fillGeneral(page, name, 'Cruza el stock con las bajas usando columnas con distinto nombre (demo).');
  await clickNext(page);
  await expectStep(page, 2);
  const id = decodeURIComponent(page.url().split('/')[5] ?? '');
  await addSource(page, 0, STOCK);
  await addSource(page, 1, BAJAS);
  await clickNext(page);
  await expectStep(page, 3);
  return id;
}

async function addNormalize(page: Page, ix: number, o: { name: string; input: string; column: string; clean: string[]; into?: string }) {
  await page.getByTestId('add-step').click();
  await page.getByTestId('add-normalize').click();
  const f = page.getByTestId(`step-${ix}`);
  await setStepName(f, o.name);
  await f.getByLabel('Qué usa como entrada').selectOption({ label: o.input });
  await f.getByRole('group', { name: /Columnas de texto a limpiar/ }).getByLabel(o.column, { exact: true }).check();
  const ed = f.locator('fieldset.cleaning');
  for (const c of o.clean) await ed.getByLabel(c, { exact: true }).check();
  if (o.into) {
    await f.getByTestId(`into-${ix}`).check();
    await f.getByLabel(/^Nombre de la columna nueva para/).fill(o.into);
  }
  return f;
}

async function addCruce(page: Page, ix: number, left: string, leftKey: string, rightKey: string, compare?: string) {
  const f = await addStep(page, 'join', ix);
  await setStepName(f, 'Cruce con bajas');
  await f.getByLabel('Datos principales (los que querés conservar)').selectOption({ label: left });
  await f.getByLabel('Buscar los datos en').selectOption({ label: 'Bajas' });
  await f.getByTestId(`add-key-${ix}`).click();
  const key = f.getByTestId(`key-${ix}-0`);
  await key.getByLabel(/^Columna en/).first().selectOption({ label: leftKey });
  const right = key.getByLabel(/^Columna en Bajas/);
  return { f, key, right, rightKey, compare };
}

async function finishCruce(page: Page, f: Locator, key: Locator, right: Locator, rightKey: string) {
  await right.selectOption({ label: rightKey });
  for (const q of ['how', 'cardinality', 'unmatched', 'duplicate'] as const) await answer(f, q);
  await f.getByLabel('Informar este cruce al operador en el resultado').check();
  void key;
}

async function outputsAndPublish(page: Page, dataset: string, cols: { label: string; format?: string }[]) {
  await page.getByLabel('Fuente cuyas filas se cuentan como procesadas').selectOption({ label: 'Stock' });
  await clickNext(page);
  await expectStep(page, 4);
  await page.getByLabel('Nombre base del archivo de reporte').fill('claves_e2e');
  await page.getByRole('radio', { name: 'Mostrar un texto' }).check();
  await addSheet(page, 0, 'Detalle', dataset, cols);
  await saveDraft(page);
  await clickNext(page);
  await expectStep(page, 5);
  await expect(page.getByTestId('validation-state')).toContainText('La receta es válida');
  await uploadTestFiles(page, FILES);
  await expect(page.getByTestId('state-stock')).toContainText(/Cargado|correcto/i);
  await expect(page.getByTestId('state-bajas')).toContainText(/Cargado|correcto/i);
  await expect(page.getByTestId('test-button')).not.toHaveAttribute('aria-disabled', 'true');
  await page.getByTestId('test-button').click();
  await expect(page.getByTestId('test-status')).toHaveAttribute('data-status', 'succeeded_with_warnings');
  await page.getByTestId('publish-button').click();
  await page.getByTestId('confirm-yes').click();
  await expect(page.getByTestId('published')).toContainText('publicada');
}

async function operatorRun(page: Page, id: string) {
  await page.goto('/');
  await page.getByTestId(`start-${id}`).click();
  await expect(page.getByTestId('step-heading')).toHaveText('Cargar archivos');
  await page.getByTestId('file-input-stock').setInputFiles(FILES.stock);
  await page.getByTestId('file-input-bajas').setInputFiles(FILES.bajas);
  await expect(page.getByTestId('state-stock')).toContainText(/Cargado|correcto/i);
  await expect(page.getByTestId('state-bajas')).toContainText(/Cargado|correcto/i);
  await page.getByTestId('continue-button').click();
  await page.getByTestId('process-button').click();
  await expect(page.getByTestId('result-title')).toHaveAttribute('data-status', 'succeeded_with_warnings');
  expect(await page.locator('body').innerText()).not.toMatch(TECH);
  const rep = await downloadBy(page, 'download-report');
  const sheet = readXlsx(rep.buf)['Detalle']!;
  return sheet;
}

/** Compara filas del reporte con los esperados a mano (importe numerico; todo vacio sale exactamente como «Sin dato»). */
function expectRows(rows: (string | number | null)[][], exp: (string | null)[][], moneyCol: number) {
  expect(rows).toHaveLength(exp.length);
  rows.forEach((r, i) => exp[i]!.forEach((v, c) => {
    const got = r[c] ?? null;
    if (c === moneyCol) expect(Number(got), `fila ${i + 2} col ${c}`).toBeCloseTo(Number(v), 2);
    else expect(got, `fila ${i + 2} col ${c}`).toBe(v);
  }));
}

let idA = '';
let idB = '';

test.describe.serial('Claves por par de columnas y limpieza de valores (ADR-0016)', () => {
  test('(a)(c)(d) admin cruza CUIL con Nro Documento comparando sin guiones ni puntos; prueba y publica', async ({ page }) => {
    test.setTimeout(240_000);
    idA = await startRecipe(page, 'Bajas de seguros A E2E (demo)');
    const { f, key, right } = await addCruce(page, 0, 'Stock', 'CUIL (texto)', 'x');
    // (c) el selector derecho solo ofrece columnas del mismo tipo
    const opts = async () => (await right.locator('option').allInnerTexts()).map((t) => t.trim());
    expect(await opts()).toEqual(expect.arrayContaining(['Nro Documento (texto)', 'Motivo baja (texto)']));
    await key.getByLabel(/^Columna en Stock/).selectOption({ label: 'Importe (importe)' });
    const importeOpts = await opts();
    expect(importeOpts.filter((t) => /\(texto\)/.test(t))).toEqual([]); // Bajas no tiene columnas de importe
    await key.getByLabel(/^Columna en Stock/).selectOption({ label: 'Producto (texto)' });
    expect((await opts()).every((t) => !/\((importe|fecha|número entero)\)/.test(t))).toBe(true);
    await key.getByLabel(/^Columna en Stock/).selectOption({ label: 'CUIL (texto)' });
    await right.selectOption({ label: 'Nro Documento (texto)' });

    // Limpiar solo para comparar: Quitar caracteres «- .»; vista previa
    await key.getByRole('button', { name: /Limpiar las claves del cruce/ }).click();
    const ed = key.locator('fieldset.cleaning');
    await ed.getByRole('button', { name: 'Agregar: Quitar caracteres' }).click();
    await ed.getByLabel(/^Caracteres a quitar/).fill('- .');
    await key.getByRole('checkbox', { name: 'Aplicar también la limpieza al resultado' }).uncheck();
    await ed.getByLabel('Probá con un ejemplo').fill('99-12345678-9');
    await expect(ed.getByTestId('cleaning-preview')).toContainText('“99-12345678-9” → Después: “99123456789”');
    for (const q of ['how', 'cardinality', 'unmatched', 'duplicate'] as const) await answer(f, q);
    await f.getByLabel('Informar este cruce al operador en el resultado').check();
    await expectNoSeriousA11y(page, 'Cruzar (con limpieza para comparar)');

    await outputsAndPublish(page, 'Cruce con bajas', [
      { label: 'CUIL' }, { label: 'Producto' }, { label: 'Importe', format: FMT_IMPORTE }, { label: 'Motivo baja' }]);
  });

  test('(a) operador ejecuta la receta A: cifras y reporte iguales a expected_claves.json (CUIL original intacto)', async ({ page }) => {
    test.setTimeout(120_000);
    const e = EXP.A;
    const sheet = await operatorRun(page, idA);
    await expect(page.getByTestId('metric-processed')).toHaveText(/^9\b/);
    await expect(page.getByTestId('join-line-cruce_con_bajas')).toContainText(`${e.join.matched} emparejadas, ${e.join.unmatched_left} sin coincidencia`);
    await expect(page.getByTestId('join-flag-cruce_con_bajas')).toContainText('Sin coincidencia no significa que esté bien');
    expect(sheet[0]).toEqual(e.headers);
    expectRows(sheet.slice(1), e.rows, 2);
    expect(sheet.slice(1).map((r) => r[0]).slice(0, 5)).toEqual(EXP.stock_cuil_original.slice(0, 5)); // sin tocar guiones/puntos/espacios
    expect(sheet.slice(1).reduce((a, r) => a + Number(r[2]), 0)).toBeCloseTo(Number(EXP.stock_total), 2);
  });

  test('(b)(d) admin arma la receta B con «Limpiar valores» antes (columna nueva) y después del cruce', async ({ page }) => {
    test.setTimeout(240_000);
    idB = await startRecipe(page, 'Bajas de seguros B E2E (demo)');
    const n0 = await addNormalize(page, 0, { name: 'Limpiar CUIL', input: 'Stock', column: 'CUIL (cuil)', clean: ['Dejar solo los números'], into: 'cuil_limpio' });
    await expect(n0.locator('fieldset.cleaning').getByTestId('cleaning-preview')).toBeVisible();
    await n0.locator('fieldset.cleaning').getByLabel('Probá con un ejemplo').fill('99-12345678-9');
    await expect(n0.locator('fieldset.cleaning').getByTestId('cleaning-preview')).toContainText('“99123456789”');
    await expectNoSeriousA11y(page, 'Limpiar valores');
    const { f, right } = await addCruce(page, 1, 'Limpiar CUIL', 'cuil_limpio (texto)', 'x');
    await finishCruce(page, f, f, right, 'Nro Documento (texto)');
    // Un solo paso con dos columnas comparte las mismas limpiezas: se usan dos pasos (ver HALLAZGO en poc-validation.md).
    await addNormalize(page, 2, { name: 'Limpiar producto', input: 'Cruce con bajas', column: 'Producto (producto)', clean: ['Pasar a mayúsculas', 'Quitar acentos'] });
    await addNormalize(page, 3, { name: 'Limpiar motivo', input: 'Limpiar producto', column: 'Motivo baja (motivo_baja)', clean: ['Primera Letra En Mayúscula'] });
    await expectNoSeriousA11y(page, 'Cruzar (par sin limpieza) y pasos de limpieza');
    await outputsAndPublish(page, 'Limpiar motivo', [
      { label: 'CUIL' }, { label: 'cuil_limpio' }, { label: 'Producto' }, { label: 'Importe', format: FMT_IMPORTE }, { label: 'Motivo baja' }]);
  });

  test('(b) operador ejecuta la receta B: valores finales exactos', async ({ page }) => {
    test.setTimeout(120_000);
    const e = EXP.B;
    const sheet = await operatorRun(page, idB);
    await expect(page.getByTestId('metric-processed')).toHaveText(/^9\b/);
    await expect(page.getByTestId('join-line-cruce_con_bajas')).toContainText(`${e.join.matched} emparejadas, ${e.join.unmatched_left} sin coincidencia`);
    expectRows(sheet.slice(1), e.rows, 3);
    expect(sheet.slice(1).reduce((a, r) => a + Number(r[3]), 0)).toBeCloseTo(Number(EXP.stock_total), 2);
  });
});
