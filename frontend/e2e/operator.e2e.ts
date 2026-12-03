import { readFileSync } from 'node:fs';
import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { listExecutions, RECIPE, startWizard, TECH, upload, uploadOk } from './helpers';

async function expectNoTechText(page: import('@playwright/test').Page) {
  const text = await page.locator('body').innerText();
  expect(text).not.toMatch(TECH);
}

async function saveDownload(page: import('@playwright/test').Page, testId: string) {
  const [dl] = await Promise.all([page.waitForEvent('download'), page.getByTestId(testId).click()]);
  const file = await dl.path();
  const buf = readFileSync(file);
  return { name: dl.suggestedFilename(), buf };
}

test.describe.serial('Operador - estadisticas de prestamos (demo)', () => {
  test('(a) camino feliz: catalogo, carga, revision, resultado con observaciones y descargas', async ({ page }) => {
    await startWizard(page);
    await uploadOk(page);
    await expectNoTechText(page);

    await page.getByTestId('continue-button').click();
    await expect(page.getByTestId('step-heading')).toHaveText('Revisar y procesar');
    await expect(page.getByTestId('process-button')).not.toHaveAttribute('aria-disabled', 'true');
    await expectNoTechText(page);

    await page.getByTestId('process-button').click();
    await expect(page.getByTestId('result-title')).toBeVisible();
    await expect(page.getByTestId('result-title')).toContainText('Terminado con observaciones');
    await expect(page.getByTestId('result-title')).toHaveAttribute('data-status', 'succeeded_with_warnings');
    await expect(page.getByTestId('warn-note')).toContainText('sin coincidencia no significa que esté bien');
    const metrics = page.getByTestId('metrics');
    await expect(metrics).toBeVisible();
    expect(await page.locator('[data-testid^="metric-"]').count()).toBeGreaterThanOrEqual(4);
    await expectNoTechText(page);

    for (const id of ['download-report', 'download-issues']) {
      const { name, buf } = await saveDownload(page, id);
      test.info().annotations.push({ type: id, description: `${name} (${buf.length} bytes)` });
      expect(name).toMatch(/\.xlsx$/);
      expect(name).toMatch(/\d{4}-?\d{2}-?\d{2}/); // fecha de ejecucion
      expect(name.toLowerCase()).toMatch(/prestamos|estad|inconsist|reporte/);
      expect(buf.length).toBeGreaterThan(0);
      expect(buf.subarray(0, 2).toString('latin1')).toBe('PK');
    }
  });

  test('(b1) archivo que no es xlsx: mensaje con archivo y que hacer, y Procesar bloqueado', async ({ page }) => {
    await startWizard(page);
    await upload(page, 'ventas', 'archivo_no_xlsx.xlsx');
    const err = page.getByTestId('error-ventas').or(page.getByTestId('issues-ventas'));
    await expect(err.first()).toContainText('archivo_no_xlsx.xlsx');
    await expect(err.first()).toContainText(/Qué hacer|Revisá|Volvé|cargá/i);
    await expectNoTechText(page);
    await upload(page, 'turnos', 'turnos_ok.xlsx');
    await expect(page.getByTestId('continue-button')).toHaveAttribute('aria-disabled', 'true');
  });

  test('(b2) falta una columna: bloqueo claro, Procesar deshabilitado con motivo visible', async ({ page }) => {
    const before = (await listExecutions(page)).length;
    await startWizard(page);
    await upload(page, 'ventas', 'ventas_falta_columna.xlsx');
    await upload(page, 'turnos', 'turnos_ok.xlsx');
    const issues = page.getByTestId('issues-ventas');
    await expect(issues).toContainText('importe');
    await expect(issues).toContainText('ventas_falta_columna.xlsx');
    await expect(issues).toContainText(/Qué hacer|Revisá|Volvé/i);
    await expectNoTechText(page);
    // Si la UI deja avanzar a la revision, alli Procesar debe seguir bloqueado.
    const cont = page.getByTestId('continue-button');
    if ((await cont.getAttribute('aria-disabled')) !== 'true') {
      await cont.click();
      if ((await page.getByTestId('step-heading').innerText()) === 'Revisar y procesar') {
        await expect(page.getByTestId('process-button')).toHaveAttribute('aria-disabled', 'true');
        await expect(page.getByTestId('process-reason')).toBeVisible();
        await page.getByTestId('process-button').click({ force: true });
        await expect(page.getByTestId('result-title')).toHaveCount(0);
      }
    }
    expect((await listExecutions(page)).length).toBe(before); // no se creo ninguna ejecucion
  });

  test('(c) reemplazar archivo invalido recupera el flujo sin perder el otro', async ({ page }) => {
    await startWizard(page);
    await upload(page, 'turnos', 'turnos_ok.xlsx');
    await expect(page.getByTestId('file-turnos')).toContainText('turnos_ok.xlsx');
    await upload(page, 'ventas', 'ventas_falta_columna.xlsx');
    await expect(page.getByTestId('issues-ventas')).toContainText('importe');
    await expect(page.getByTestId('continue-button')).toHaveAttribute('aria-disabled', 'true');
    // Reemplazo (archivo invalido: sin confirmacion)
    await upload(page, 'ventas', 'ventas_ok.xlsx');
    await expect(page.getByTestId('file-ventas')).toContainText('ventas_ok.xlsx');
    await expect(page.getByTestId('file-turnos')).toContainText('turnos_ok.xlsx');
    await expect(page.getByTestId('continue-button')).not.toHaveAttribute('aria-disabled', 'true');
    await page.getByTestId('continue-button').click();
    await expect(page.getByTestId('process-button')).not.toHaveAttribute('aria-disabled', 'true');
  });

  test('(c2) reemplazar un archivo valido pide confirmacion y conserva el otro', async ({ page }) => {
    await startWizard(page);
    await uploadOk(page);
    await page.getByTestId('pick-ventas').click();
    await expect(page.getByTestId('confirm-yes')).toBeVisible();
    await page.getByTestId('confirm-no').click();
    await expect(page.getByTestId('file-ventas')).toContainText('ventas_ok.xlsx');
    await expect(page.getByTestId('file-turnos')).toContainText('turnos_ok.xlsx');
  });

  test('(d) doble clic en Procesar crea una sola ejecucion', async ({ page }) => {
    const before = (await listExecutions(page)).length;
    await startWizard(page);
    await uploadOk(page);
    await page.getByTestId('continue-button').click();
    const btn = page.getByTestId('process-button');
    await expect(btn).not.toHaveAttribute('aria-disabled', 'true');
    await btn.dblclick();
    await expect(page.getByTestId('result-title')).toBeVisible();
    const after = await listExecutions(page);
    expect(after.length - before).toBe(1);
  });

  test('(e) el historial muestra las ejecuciones con estado en texto', async ({ page }) => {
    await page.goto('/historial');
    const table = page.getByTestId('history-table');
    await expect(table).toBeVisible();
    const execs = await listExecutions(page);
    expect(execs.length).toBeGreaterThanOrEqual(2);
    await expect(table.locator('tbody tr')).toHaveCount(execs.length);
    await expect(table.locator('tbody tr').first()).toContainText('Terminado con observaciones');
    await expect(table.locator('tbody tr').first()).toContainText('Estadísticas de préstamos');
    await expectNoTechText(page);
  });

  test('(f) camino feliz solo con teclado y sin texto tecnico', async ({ page }) => {
    await page.goto('/');
    await expect(page.getByTestId(`start-${RECIPE}`)).toBeVisible();
    // Foco hasta «Iniciar» y Enter.
    const start = page.getByTestId(`start-${RECIPE}`);
    for (let i = 0; i < 15; i++) {
      if (await start.evaluate((el) => el === document.activeElement)) break;
      await page.keyboard.press('Tab');
    }
    await expect(start).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(page.getByTestId('step-heading')).toHaveText('Cargar archivos');

    // Los archivos se asignan al input (el selector nativo del SO no es automatizable); el resto es teclado.
    await uploadOk(page);
    const cont = page.getByTestId('continue-button');
    await cont.focus();
    await expect(cont).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(page.getByTestId('step-heading')).toHaveText('Revisar y procesar');
    const proc = page.getByTestId('process-button');
    await proc.focus();
    await expect(proc).toBeFocused();
    const outline = await proc.evaluate((el) => getComputedStyle(el).outlineStyle + '|' + getComputedStyle(el).outlineWidth + '|' + getComputedStyle(el).boxShadow);
    expect(outline).not.toMatch(/^none\|0px\|none$/); // foco visible
    await page.keyboard.press('Enter');
    await expect(page.getByTestId('result-title')).toBeVisible();
    await expectNoTechText(page);
  });

  test('(g) axe: sin violaciones serias en catalogo, carga y resultado', async ({ page }) => {
    const check = async (label: string) => {
      const r = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa']).analyze();
      const bad = r.violations.filter((v) => v.impact === 'serious' || v.impact === 'critical');
      expect(bad.map((v) => `${label}: ${v.id} (${v.nodes.length})`)).toEqual([]);
    };
    await page.goto('/');
    await expect(page.getByTestId(`start-${RECIPE}`)).toBeVisible();
    await check('catalogo');
    await startWizard(page);
    await uploadOk(page);
    await check('carga');
    await page.getByTestId('continue-button').click();
    await check('revision');
    await page.getByTestId('process-button').click();
    await expect(page.getByTestId('result-title')).toBeVisible();
    await check('resultado');
  });
});
