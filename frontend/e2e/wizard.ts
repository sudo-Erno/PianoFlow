// Helpers para manejar el asistente de recetas (administrador) como lo haria una persona: solo roles, etiquetas y textos visibles.
import AxeBuilder from '@axe-core/playwright';
import { expect, type Locator, type Page } from '@playwright/test';

export interface ColSpec {
  header: string;
  type: 'string' | 'integer' | 'decimal' | 'date';
  /** Etiquetas visibles de «Limpieza del texto». */
  clean?: string[];
  dates?: string[];
  decimals?: number;
  decimalSep?: 'coma' | 'punto';
  thousands?: '.' | ',';
  /** Marca «Puede estar vacía». */
  nullable?: boolean;
}
export interface SourceSpec {
  label: string; help: string; sheet: string; multiple?: boolean; cols: ColSpec[];
}

export const CLEAN = {
  trim: 'Quitar espacios al principio y al final', collapse: 'Juntar espacios repetidos', upper: 'Pasar a mayúsculas',
};
export const DATES = { dmy: 'día/mes/año (31/12/2026)', ymd: 'año-mes-día (2026-12-31)' };

/** Viola si hay problemas serios o criticos de WCAG A/AA. Devuelve el detalle para adjuntarlo. */
export async function expectNoSeriousA11y(page: Page, where: string) {
  const r = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
  const bad = r.violations.filter((v) => v.impact === 'serious' || v.impact === 'critical');
  expect(bad.map((v) => `${where}: ${v.id} (${v.impact}) ${v.nodes.slice(0, 2).map((n) => n.target.join(' ')).join(', ')}`), `axe en ${where}`).toEqual([]);
  return r.violations.filter((v) => !bad.includes(v)).map((v) => `${v.id}(${v.impact})`);
}

export const stepTitle = (page: Page) => page.getByTestId('step-title');
export async function expectStep(page: Page, n: number) {
  await expect(stepTitle(page)).toContainText(`Paso ${n} de 5`);
}
export async function clickNext(page: Page) {
  const b = page.getByTestId('next-button');
  await expect(b).not.toHaveAttribute('aria-disabled', 'true');
  await b.click();
}

export async function fillGeneral(page: Page, name: string, description: string) {
  await page.getByLabel('Nombre del proceso').fill(name);
  await page.getByLabel('Descripción en una frase').fill(description);
  await page.getByRole('radio', { name: /La mitad hacia arriba/ }).check();
}

async function setColumn(card: Locator, ix: number, cx: number, c: ColSpec) {
  await card.getByTestId(`add-column-${ix}`).click();
  const row = card.getByTestId(`col-${ix}-${cx}`);
  await row.getByRole('textbox').fill(c.header);
  await row.getByRole('combobox').selectOption(c.type);
  if (c.nullable) await row.getByLabel('Puede estar vacía').check();
  const needsPanel = c.clean?.length || c.dates?.length || c.type === 'decimal';
  if (!needsPanel) return;
  const toggle = row.getByRole('button', { name: /^Editar/ });
  await toggle.click();
  for (const l of c.clean ?? []) await card.getByLabel(l).check();
  for (const l of c.dates ?? []) await card.getByLabel(l).check();
  if (c.type === 'decimal') {
    await card.getByLabel('Cantidad de decimales').fill(String(c.decimals ?? 2));
    await card.getByRole('radio', { name: c.decimalSep === 'punto' ? /^Punto/ : /^Coma/ }).check();
    if (c.thousands) await card.getByLabel('Separador de miles (si lo trae)').selectOption(c.thousands);
  }
  await toggle.click();
}

export async function addSource(page: Page, ix: number, s: SourceSpec) {
  await page.getByTestId('add-source').click();
  const card = page.getByTestId(`source-card-${ix}`);
  const label = card.getByLabel('Nombre visible para el operador');
  await label.fill(s.label);
  await label.blur();
  await card.getByLabel('Ayuda para el operador').fill(s.help);
  await card.getByLabel('Hoja del Excel').fill(s.sheet);
  await card.getByLabel('Fila donde están los títulos').fill('1');
  if (s.multiple) {
    await card.getByTestId(`multiple-${ix}`).check();
    await card.getByLabel('Agregar una columna que indique de qué archivo viene cada fila').check();
  }
  for (let cx = 0; cx < s.cols.length; cx++) await setColumn(card, ix, cx, s.cols[cx]!);
}

export async function addStep(page: Page, op: 'union' | 'join' | 'filter' | 'deduplicate' | 'aggregate' | 'calculate', ix: number) {
  await page.getByTestId('add-step').click();
  await page.getByTestId(`add-${op}`).click();
  const f = page.getByTestId(`step-${ix}`);
  await expect(f.getByLabel('Nombre del paso')).toBeVisible();
  return f;
}

export async function setStepName(step: Locator, name: string) {
  const n = step.getByLabel('Nombre del paso');
  await n.fill(name);
  await n.blur();
}

export interface JoinSpec { name: string; left: string; right: string; keys: string[]; skipQuestion?: 'how' | 'cardinality' | 'unmatched' | 'duplicate'; report?: boolean }

const Q = {
  how: { group: /¿Qué hacer con las filas de/, option: /Conservar todas las filas de/ },
  cardinality: { group: /¿Cuántas filas de/, option: /como máximo una fila/ },
  unmatched: { group: /¿Qué hacer cuando una fila de/, option: /Avisar y seguir/ },
  duplicate: { group: /¿Qué hacer si la columna en común está repetida/, option: /Avisar y seguir/ },
} as const;
export type Question = keyof typeof Q;
export async function answer(step: Locator, q: Question) {
  await step.getByRole('group', { name: Q[q].group }).getByRole('radio', { name: Q[q].option }).check();
}

export async function fillJoin(step: Locator, j: JoinSpec) {
  await setStepName(step, j.name);
  await step.getByLabel('Datos principales (los que querés conservar)').selectOption({ label: j.left });
  await step.getByLabel('Buscar los datos en').selectOption({ label: j.right });
  for (const k of j.keys) await step.getByRole('group', { name: /¿Con qué columnas se reconocen/ }).getByLabel(k, { exact: true }).check();
  for (const q of ['how', 'cardinality', 'unmatched', 'duplicate'] as Question[]) if (q !== j.skipQuestion) await answer(step, q);
  if (j.report !== false) await step.getByLabel('Informar este cruce al operador en el resultado').check();
}

export async function addSheet(page: Page, ix: number, name: string, dataset: string, cols: { label: string; format?: string }[], sortBy?: string[]) {
  await page.getByTestId('add-sheet').click();
  const sh = page.getByTestId(`sheet-${ix}`);
  await sh.getByLabel('Nombre de la hoja').fill(name);
  await sh.getByLabel('Datos de').selectOption({ label: dataset });
  for (let i = 0; i < cols.length; i++) {
    await sh.getByLabel('Agregar columna').selectOption({ label: cols[i]!.label });
    if (cols[i]!.format) await sh.getByTestId(`ocol-${ix}-${i}`).getByLabel('Formato').selectOption({ label: cols[i]!.format });
  }
  for (const s of sortBy ?? []) await sh.getByRole('group', { name: /Ordenar por/ }).getByLabel(s, { exact: true }).check();
}

export async function saveDraft(page: Page) {
  await page.getByTestId('save-button').click();
  await expect(page.getByTestId('save-status')).toContainText(/Guardado a las|Sin cambios pendientes/);
}

export async function uploadTestFiles(page: Page, files: Record<string, string | string[]>) {
  for (const [id, f] of Object.entries(files)) await page.getByTestId(`file-input-${id}`).setInputFiles(f);
}
