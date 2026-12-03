import { randomUUID } from 'node:crypto';
import { expect, test, type Page } from '@playwright/test';
import { apiCall, downloadBy, excelDate, fxc, readXlsx, TECH } from './helpers';

// Datos sinteticos de fixtures/synthetic/demo_consolidado. Los esperados se calculan APARTE del motor
// (expected_consolidado.json, hecho a mano); aca solo se re-expresan.
const PARTS = ['ventas_parte1.xlsx', 'ventas_parte2.xlsx', 'ventas_parte3.xlsx'];

async function startConsolidado(page: Page) {
  await page.goto('/');
  await page.getByTestId('start-demo_consolidado').click();
  await expect(page.getByTestId('step-heading')).toHaveText('Cargar archivos');
}

async function names(page: Page, id = 'ventas') {
  const n = await page.locator(`[data-testid^="item-${id}-"][data-state]`).count();
  const out: string[] = [];
  for (let i = 1; i <= n; i++) out.push((await page.getByTestId(`item-${id}-${i}`).locator('strong').first().innerText()).trim());
  return out;
}

test.describe('Operador - demo_consolidado (varios archivos apilados y dos cruces)', () => {
  test('(1) carga 3 ventas + turnos + sucursales, reordena, procesa y verifica cifras y reporte', async ({ page }) => {
    await startConsolidado(page);
    await page.getByTestId('file-input-ventas').setInputFiles(PARTS.map(fxc));
    await page.getByTestId('file-input-turnos').setInputFiles(fxc('turnos.xlsx'));
    await page.getByTestId('file-input-sucursales').setInputFiles(fxc('sucursales.xlsx'));
    for (let i = 1; i <= 3; i++) await expect(page.getByTestId(`item-state-ventas-${i}`)).toContainText('Correcto');
    await expect(page.getByTestId('total-ventas')).toContainText('15');
    await expect(page.getByTestId('state-turnos')).toContainText(/Cargado|correcto/i);
    await expect(page.getByTestId('state-sucursales')).toContainText(/Cargado|correcto/i);
    expect(await names(page)).toEqual(PARTS);

    // Subir / bajar: parte1 baja -> [2,1,3]; parte3 sube -> [2,3,1]; el 2.o baja -> [2,1,3].
    await page.getByTestId('down-ventas-1').click();
    expect(await names(page)).toEqual([PARTS[1], PARTS[0], PARTS[2]]);
    await page.getByTestId('up-ventas-3').click();
    expect(await names(page)).toEqual([PARTS[1], PARTS[2], PARTS[0]]);
    await page.getByTestId('down-ventas-2').click();
    expect(await names(page)).toEqual([PARTS[1], PARTS[0], PARTS[2]]);
    // Botones de los extremos deshabilitados (texto accesible, no solo estilo).
    await expect(page.getByTestId('up-ventas-1')).toHaveAttribute('aria-disabled', 'true');
    await expect(page.getByTestId('down-ventas-3')).toHaveAttribute('aria-disabled', 'true');

    await page.getByTestId('continue-button').click();
    await expect(page.getByTestId('step-heading')).toHaveText('Revisar y procesar');
    expect(await names(page).catch(() => [])).toBeDefined();
    await expect(page.getByTestId('review-files-ventas')).toContainText(PARTS[1]!);
    await page.getByTestId('process-button').click();

    await expect(page.getByTestId('result-title')).toHaveAttribute('data-status', 'succeeded_with_warnings');
    expect(await page.locator('body').innerText()).not.toMatch(TECH);
    await expect(page.getByTestId('metric-processed')).toHaveText(/^15\b/);
    // Cifras por cruce = expected_consolidado.json (turnos 12/3, sucursales 13/2).
    const t = page.getByTestId('join-line-rel_turnos');
    await expect(t).toContainText('Cruce con turnos');
    await expect(t).toContainText('12 emparejadas');
    await expect(t).toContainText('3 sin coincidencia');
    const s = page.getByTestId('join-line-rel_sucursales');
    await expect(s).toContainText('Cruce con sucursales');
    await expect(s).toContainText('13 emparejadas');
    await expect(s).toContainText('2 sin coincidencia');
    await expect(page.getByTestId('join-flag-rel_turnos')).toContainText('Sin coincidencia no significa que esté bien');
    await expect(page.getByTestId('used-files')).toContainText('3 archivos');

    // API: summary.joins y orden de los archivos usados.
    const id = page.url().split('/').pop()!;
    const ex = await apiCall(page, 'op_demo', 'GET', `/executions/${id}`);
    expect(ex.status).toBe(200);
    const joins = ex.body.summary.joins as Array<Record<string, number | string>>;
    expect(joins.map((j) => j.step_id)).toEqual(['rel_turnos', 'rel_sucursales']);
    expect([joins[0]!.matched, joins[0]!.unmatched_left, joins[0]!.left_rows]).toEqual([12, 3, 15]);
    expect([joins[1]!.matched, joins[1]!.unmatched_left, joins[1]!.left_rows]).toEqual([13, 2, 15]);
    expect(ex.body.inputs.filter((i: any) => i.input_id === 'ventas').map((i: any) => i.original_filename)).toEqual([PARTS[1], PARTS[0], PARTS[2]]);

    // Reporte: abrir el xlsx y comparar contra lo calculado a mano.
    const rep = await downloadBy(page, 'download-report');
    expect(rep.name).toMatch(/consolidadas.*\d{4}-?\d{2}-?\d{2}|\d{4}-?\d{2}-?\d{2}.*consolidadas/i);
    const wb = readXlsx(rep.buf);
    expect(Object.keys(wb)).toEqual(expect.arrayContaining(['Resumen por región', 'Detalle de operaciones']));
    const det = wb['Detalle de operaciones']!;
    expect(det[0]).toEqual(['Operación', 'Fecha', 'Sucursal', 'Región', 'Canal', 'Importe', 'Archivo de origen']);
    const rows = det.slice(1);
    expect(rows).toHaveLength(15);
    const total = rows.reduce((a, r) => a + Number(r[5]), 0);
    expect(total).toBeCloseTo(8288.45, 2);
    // archivo_origen sigue el orden de carga [parte2, parte1, parte3]: OP-2xxxxx -> 1, OP-1xxxxx -> 2, OP-3xxxxx -> 3.
    const origen: Record<string, string> = { '1': '2', '2': '1', '3': '3' };
    for (const r of rows) expect(String(r[6])).toBe(origen[String(r[0]).charAt(3)]);
    expect(rows.map((r) => r[0])).toEqual([...rows.map((r) => r[0])].sort()); // sort_by operacion_id
    expect(excelDate(Number(rows[0]![1]))).toBe('2026-11-28');
    // Sin coincidencia visible como «Sin dato», no oculto.
    expect(rows.filter((r) => r[4] === 'Sin dato')).toHaveLength(3);
    expect(rows.filter((r) => r[3] === 'Sin dato')).toHaveLength(2);

    const res = wb['Resumen por región']!;
    expect(res[0]).toEqual(['Región', 'Canal', 'Cantidad de operaciones', 'Importe total']);
    const exp = [
      ['Norte', 'PRESENCIAL', 2, 3200.25], ['Norte', 'WEB', 2, 1501.0], ['Norte', 'Sin dato', 1, 80.0],
      ['Sur', 'PRESENCIAL', 1, 400.0], ['Sur', 'TELEFONICO', 1, 250.75], ['Sur', 'WEB', 2, 1500.0],
      ['Centro', 'PRESENCIAL', 1, 45.45], ['Centro', 'TELEFONICO', 1, 150.0], ['Centro', 'WEB', 1, 1000.0], ['Centro', 'Sin dato', 1, 60.0],
      ['Sin dato', 'TELEFONICO', 1, 90.9], ['Sin dato', 'Sin dato', 1, 10.1],
    ];
    const key = (r: (string | number | null)[]) => `${r[0]}|${r[1]}|${r[2]}|${Number(r[3]).toFixed(2)}`;
    expect(res.slice(1).map(key).sort()).toEqual(exp.map(key).sort());
    expect(res.slice(1).reduce((a, r) => a + Number(r[2]), 0)).toBe(15);
    expect(res.slice(1).reduce((a, r) => a + Number(r[3]), 0)).toBeCloseTo(8288.45, 2);

    // Inconsistencias: una fila por cada registro sin coincidencia (3 + 2) como minimo.
    const iss = await downloadBy(page, 'download-issues');
    const iw = readXlsx(iss.buf);
    test.info().annotations.push({ type: 'issues-sheets', description: Object.keys(iw).join(' | ') });
    const det2 = iw['Detalle'] ?? [];
    expect(det2[0]).toEqual(['Severidad', 'Fuente / paso', 'Archivo', 'Fila Excel', 'Columna', 'Motivo', 'Código']);
    const col = (sheet: (string | number | null)[][], h: string) => (sheet[0] ?? []).indexOf(h);
    const [cSev, cSrc, cFile, cRow, cWhy] = ['Severidad', 'Fuente / paso', 'Archivo', 'Fila Excel', 'Motivo'].map((h) => col(det2, h)) as [number, number, number, number, number];
    const pairs = (step: string, sev: string) => det2.slice(1).filter((r) => String(r[cSrc]).endsWith(`/ ${step}`) && r[cSev] === sev)
      .map((r) => `${r[cFile] === '' ? '-' : r[cFile]}:${r[cRow]}`).sort();
    // Orden de carga [parte2, parte1, parte3] = archivos 1, 2, 3. Sin coincidencia en turnos: OP-200004 (archivo 1, fila 5),
    // OP-100005 (archivo 2, fila 6), OP-300003 (archivo 3, fila 4). El Excel de turnos (OP-999999) no tiene numero de archivo.
    expect(pairs('Cruce con turnos', 'Advertencia')).toEqual(['1:5', '2:6', '3:4']);
    expect(pairs('Cruce con turnos', 'Informativo')).toEqual(['-:14']);
    // H3: ambos son fila 4 pero se distinguen por archivo (parte2 = 1, parte3 = 3).
    expect(pairs('Cruce con sucursales', 'Advertencia')).toEqual(['1:4', '3:4']);
    // H4: textos para personas; ni ids de paso ni codigos como texto principal.
    for (const r of det2.slice(1)) {
      expect(String(r[cWhy]).trim(), 'Motivo no vacio').not.toBe('');
      expect(String(r[cSrc])).not.toMatch(/rel_\w+/);
    }
    const obs = iw['Observaciones'] ?? [];
    expect(obs[0]![0]).toBe('Severidad');
    expect(obs[0]![obs[0]!.length - 1]).toBe('Código'); // el codigo va al final, como referencia para soporte
    for (const r of obs.slice(1)) {
      expect(String(r[col(obs, 'Descripción')])).not.toMatch(/UNMATCHED_ROWS|rel_\w+/);
      expect(String(r[col(obs, 'Archivo / paso')])).not.toMatch(/rel_\w+/);
    }
    expect(obs.slice(1).filter((r) => r[0] === 'Advertencia').map((r) => Number(r[col(obs, 'Cantidad')])).sort()).toEqual([2, 3]);
    expect(obs.map((r) => String(r[col(obs, 'Descripción')])).join(' ')).not.toMatch(/\b1 registros\b/);
  });

  test('(2a) archivo con otra estructura como 2.o: la fuente se bloquea con mensaje por archivo y los demas se conservan', async ({ page }) => {
    await startConsolidado(page);
    await page.getByTestId('file-input-ventas').setInputFiles([fxc('ventas_parte1.xlsx'), fxc('ventas_otra_estructura.xlsx'), fxc('ventas_parte3.xlsx')]);
    await page.getByTestId('file-input-turnos').setInputFiles(fxc('turnos.xlsx'));
    await page.getByTestId('file-input-sucursales').setInputFiles(fxc('sucursales.xlsx'));
    await expect(page.getByTestId('item-state-ventas-2')).toContainText('Con errores');
    await expect(page.getByTestId('item-state-ventas-1')).toContainText('Correcto');
    await expect(page.getByTestId('item-state-ventas-3')).toContainText('Correcto');
    const issues = page.getByTestId('issues-ventas-2');
    await expect(issues).toContainText('ventas_otra_estructura.xlsx');
    await expect(issues).toContainText('importe');
    await expect(issues).toContainText(/Qué hacer|Revisá|Volvé|exportación/i);
    await expect(page.getByTestId('blocked-ventas')).toContainText('ventas_otra_estructura.xlsx');
    await expect(page.getByTestId('blocked-ventas')).toContainText('archivo 2 de 3');
    await expect(page.getByTestId('state-ventas')).toContainText('1 archivo para corregir');
    expect(await page.locator('body').innerText()).not.toMatch(TECH);
    // Los otros dos archivos siguen en la lista, en orden, sin issues propios.
    expect(await names(page)).toEqual(['ventas_parte1.xlsx', 'ventas_otra_estructura.xlsx', 'ventas_parte3.xlsx']);
    await expect(page.getByTestId('issues-ventas-1')).toHaveCount(0);
    await expect(page.getByTestId('continue-button')).toHaveAttribute('aria-disabled', 'true');
    await expect(page.getByTestId('continue-reason')).toBeVisible();
    // Las otras fuentes no se pierden.
    await expect(page.getByTestId('state-turnos')).toContainText(/Cargado|correcto/i);
    await expect(page.getByTestId('state-sucursales')).toContainText(/Cargado|correcto/i);

    // Quitar el archivo problematico (con confirmacion) desbloquea.
    await page.getByTestId('remove-ventas-2').click();
    await page.getByTestId('confirm-yes').click();
    expect(await names(page)).toEqual(['ventas_parte1.xlsx', 'ventas_parte3.xlsx']);
    await expect(page.getByTestId('blocked-ventas')).toHaveCount(0);
    await expect(page.getByTestId('continue-button')).not.toHaveAttribute('aria-disabled', 'true');
    await page.getByTestId('continue-button').click();
    await expect(page.getByTestId('process-button')).not.toHaveAttribute('aria-disabled', 'true');
  });

  test('(2b) mas de 10 archivos: la UI informa TOO_MANY_FILES en espanol y no permite avanzar; la API responde 422', async ({ page }) => {
    await startConsolidado(page);
    await page.getByTestId('file-input-ventas').setInputFiles(Array.from({ length: 11 }, () => fxc('ventas_parte1.xlsx')));
    await page.getByTestId('file-input-turnos').setInputFiles(fxc('turnos.xlsx'));
    await page.getByTestId('file-input-sucursales').setInputFiles(fxc('sucursales.xlsx'));
    await expect(page.getByTestId('error-ventas')).toContainText(/11 archivos|máximo es 10|10 archivos/);
    await expect(page.getByTestId('error-ventas')).toContainText(/Quitá 1|Quitá/);
    expect(await page.locator('body').innerText()).not.toMatch(TECH);
    const shown = (await names(page)).length;
    expect(shown).toBeLessThanOrEqual(10); // no se apila de mas en silencio
    test.info().annotations.push({ type: 'archivos-listados', description: String(shown) });

    // Contrato de API: 11 uploads validos + POST /executions -> 422 TOO_MANY_FILES.
    const ids: string[] = [];
    for (let i = 0; i < 11; i++) {
      const r = await page.request.post('http://localhost:5173/api/v1/uploads', {
        headers: { 'X-Dev-User': 'op_demo' },
        multipart: { recipe_id: 'demo_consolidado', input_id: 'ventas', file: { name: 'ventas_parte1.xlsx', mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', buffer: (await import('node:fs')).readFileSync(fxc('ventas_parte1.xlsx')) } },
      });
      expect(r.status(), await r.text()).toBeLessThan(300);
      ids.push((await r.json()).upload_id);
    }
    const tu = await page.request.post('http://localhost:5173/api/v1/uploads', { headers: { 'X-Dev-User': 'op_demo' }, multipart: { recipe_id: 'demo_consolidado', input_id: 'turnos', file: { name: 'turnos.xlsx', mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', buffer: (await import('node:fs')).readFileSync(fxc('turnos.xlsx')) } } });
    const su = await page.request.post('http://localhost:5173/api/v1/uploads', { headers: { 'X-Dev-User': 'op_demo' }, multipart: { recipe_id: 'demo_consolidado', input_id: 'sucursales', file: { name: 'sucursales.xlsx', mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', buffer: (await import('node:fs')).readFileSync(fxc('sucursales.xlsx')) } } });
    const ex = await apiCall(page, 'op_demo', 'POST', '/executions', {
      recipe_id: 'demo_consolidado', recipe_version: 1, idempotency_key: randomUUID(),
      uploads: { ventas: ids, turnos: (await tu.json()).upload_id, sucursales: (await su.json()).upload_id },
    });
    expect(ex.status).toBe(422);
    expect(JSON.stringify(ex.body)).toContain('TOO_MANY_FILES');
  });
});
