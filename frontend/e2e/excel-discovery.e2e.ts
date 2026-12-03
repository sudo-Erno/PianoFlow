import path from 'node:path';
import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { apiCall, asUser, fx, readXlsx } from './helpers';
import { addSheet, addStep, clickNext, expectNoSeriousA11y, expectStep, fillGeneral, fillJoin } from './wizard';

test('crea, prueba y publica una receta desde Excel con encabezados desplazados, sin escribir hojas ni columnas', async ({ page }) => {
  test.setTimeout(120_000);
  await asUser(page, 'op_demo');
  await page.goto('/admin/recetas/nueva');
  await fillGeneral(page, 'Cruce desde Excel E2E', 'Selecciona hojas y columnas de archivos ficticios.');
  await clickNext(page);
  await expectStep(page, 2);

  await page.getByTestId('sample-files').setInputFiles([fx('ventas_encabezado_desplazado.xlsx'), fx('turnos_ok.xlsx')]);
  const ventas = page.getByTestId('source-card-0');
  const turnos = page.getByTestId('source-card-1');
  await expect(turnos).toBeVisible();
  await ventas.getByLabel('Nombre visible para el operador').fill('Ventas');
  await turnos.getByLabel('Nombre visible para el operador').fill('Turnos');
  await ventas.getByLabel('Hoja del Excel').selectOption('Ventas');
  await ventas.getByLabel('Fila donde están los títulos').fill('3');
  await expect(ventas.getByRole('checkbox', { name: 'Usar operacion_id (columna A)' })).toBeVisible();
  await ventas.getByRole('button', { name: 'Usar columnas seleccionadas' }).click();
  await turnos.getByLabel('Hoja del Excel').selectOption('Turnos');
  await turnos.getByLabel('Fila donde están los títulos').fill('1');
  await turnos.getByRole('button', { name: 'Usar columnas seleccionadas' }).click();
  await expectNoSeriousA11y(page, 'selección de hojas y columnas');
  await page.screenshot({ path: test.info().outputPath('fuentes-detectadas.png'), fullPage: true });

  // Preprocesamiento de la clave desde la columna detectada.
  const key = ventas.getByTestId('col-0-0');
  await key.getByRole('button', { name: /^Editar/ }).click();
  await ventas.getByLabel('Quitar espacios al principio y al final', { exact: true }).check();
  await ventas.getByLabel('Pasar a mayúsculas', { exact: true }).check();
  await key.getByRole('button', { name: /^Editar/ }).click();
  await clickNext(page);
  await expectStep(page, 3);
  const join = await addStep(page, 'join', 0);
  await fillJoin(join, { name: 'Cruce con turnos', left: 'Ventas', right: 'Turnos', keys: ['operacion_id'] });
  await page.getByLabel('Fuente cuyas filas se cuentan como procesadas').selectOption({ label: 'Ventas' });
  await clickNext(page);
  await expectStep(page, 4);
  await page.getByLabel('Nombre base del archivo de reporte').fill('cruce_excel');
  await page.getByRole('radio', { name: 'Dejar la celda en blanco' }).check();
  await addSheet(page, 0, 'Resultado', 'Cruce con turnos', [{ label: 'operacion_id' }, { label: 'canal' }]);
  await clickNext(page);
  await expectStep(page, 5);

  const recipeId = decodeURIComponent(page.url().split('/')[5]!);
  const response = await apiCall(page, 'op_demo', 'GET', `/admin/recipes/${recipeId}/versions/1`);
  expect(response.status).toBe(200);
  const def = response.body.definition;
  expect(def.inputs[0].sheet).toBe('Ventas');
  expect(def.inputs[0].header_row).toBe(3);
  expect(def.inputs[0].columns[0].normalize).toEqual(['trim', 'upper']);
  expect(def.inputs[1].sheet).toBe('Turnos');
  for (const source of def.inputs) {
    const file = source.label === 'Ventas' ? 'ventas_encabezado_desplazado.xlsx' : 'turnos_ok.xlsx';
    await page.getByTestId(`file-input-${source.id}`).setInputFiles(fx(file));
  }
  await expect(page.getByTestId('test-button')).not.toHaveAttribute('aria-disabled', 'true');
  await page.getByTestId('test-button').click();
  await expect(page.getByTestId('test-status')).toContainText('Prueba terminada', { timeout: 30_000 });
  const preview = page.getByTestId('result-preview');
  await expect(preview.getByRole('table')).toBeVisible();
  await expect(preview.getByRole('columnheader', { name: 'operacion_id', exact: true })).toBeVisible();
  await expect(preview.getByRole('row')).toHaveCount(13);
  await preview.getByLabel('Archivo de la vista previa').selectOption({ label: 'Inconsistencias' });
  await expect(preview.getByRole('table')).toBeVisible();
  await preview.getByLabel('Hoja de la vista previa').selectOption('Detalle');
  await expect(preview.getByRole('columnheader', { name: 'Motivo', exact: true })).toBeVisible();
  await preview.getByLabel('Archivo de la vista previa').selectOption({ label: 'Reporte final' });
  await expect(preview.getByRole('columnheader', { name: 'operacion_id', exact: true })).toBeVisible();
  await expectNoSeriousA11y(page, 'vista previa del resultado de la prueba');
  await preview.screenshot({ path: test.info().outputPath('vista-previa-resultado.png') });
  const [download] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Descargar reporte de la prueba' }).click()]);
  const report = { name: download.suggestedFilename(), buf: readFileSync((await download.path())!) };
  const rows = readXlsx(report.buf)['Resultado']!;
  expect(rows).toHaveLength(13); // encabezado + 12 ventas
  await page.getByTestId('publish-button').click();
  await page.getByTestId('confirm-yes').click();
  await expect(page.getByTestId('published')).toBeVisible();
  expect(path.extname(report.name)).toBe('.xlsx');
});

test('lista varias hojas reales y permite usar dos hojas del mismo libro', async ({ page }) => {
  await asUser(page, 'op_demo');
  await page.goto('/admin/recetas/nueva');
  await fillGeneral(page, 'Dos hojas desde Excel E2E', 'Lee hojas distintas de un mismo archivo ficticio.');
  await clickNext(page);
  await page.getByTestId('sample-files').setInputFiles(fx('ventas_variantes_ok.xlsx'));
  const first = page.getByTestId('source-card-0');
  await expect(first.getByLabel('Hoja del Excel')).toBeVisible();
  await expect(first.getByLabel('Hoja del Excel').locator('option')).toHaveText(['Elegí una hoja del archivo', 'Portada', 'Ventas']);
  await first.getByLabel('Hoja del Excel').selectOption('Portada');
  await first.getByLabel('Fila donde están los títulos').fill('1');
  await expect(first.getByRole('heading', { name: /Columnas detectadas en «Portada»/ })).toBeVisible();
  await first.getByLabel('Hoja del Excel').selectOption('Ventas');
  await expect(first.getByRole('heading', { name: /Columnas detectadas en «Ventas»/ })).toBeVisible();
  await first.getByRole('button', { name: 'Usar columnas seleccionadas' }).click();
  await first.getByRole('button', { name: 'Usar otra hoja de este Excel' }).click();
  const second = page.getByTestId('source-card-1');
  await second.getByLabel('Hoja del Excel').selectOption('Portada');
  await second.getByLabel('Fila donde están los títulos').fill('1');
  await expect(second.getByRole('heading', { name: /Columnas detectadas en «Portada»/ })).toBeVisible();
  await expect(first.getByLabel('Hoja del Excel')).toHaveValue('Ventas');
  await expect(second.getByLabel('Hoja del Excel')).toHaveValue('Portada');
});
