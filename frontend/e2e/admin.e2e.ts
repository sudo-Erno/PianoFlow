import { readFileSync } from 'node:fs';
import path from 'node:path';
import { expect, test } from '@playwright/test';
import { apiCall, asUser, downloadBy, fxc, readXlsx, TECH, FIX_CONS } from './helpers';
import {
  addSheet, addSource, addStep, answer, CLEAN, clickNext, DATES, expectNoSeriousA11y, expectStep, fillGeneral, fillJoin, saveDraft,
  setStepName, uploadTestFiles, type SourceSpec,
} from './wizard';

// Datos sinteticos: mismas columnas que recipes/examples/demo_consolidado.json. Las politicas (duplicados, faltantes,
// redondeo) las contesta la persona en el asistente; nada se infiere. PENDIENTE_VALIDACION_FUNCIONAL: todo ficticio.
const VENTAS: SourceSpec = {
  label: 'Ventas', help: 'Exportaciones de ventas con la misma estructura. Hoja «Ventas», títulos en la fila 1.', sheet: 'Ventas', multiple: true,
  cols: [
    { header: 'operacion_id', type: 'string', clean: [CLEAN.trim, CLEAN.upper] },
    { header: 'fecha', type: 'date', dates: [DATES.dmy, DATES.ymd] },
    { header: 'sucursal', type: 'string', clean: [CLEAN.trim, CLEAN.collapse, CLEAN.upper] },
    { header: 'importe', type: 'decimal', decimals: 2, decimalSep: 'coma', thousands: '.' },
  ],
};
const TURNOS: SourceSpec = {
  label: 'Turnos', help: 'Exportación de turnos. Hoja «Turnos», títulos en la fila 1.', sheet: 'Turnos',
  cols: [
    { header: 'operacion_id', type: 'string', clean: [CLEAN.trim, CLEAN.upper] },
    { header: 'canal', type: 'string', clean: [CLEAN.trim, CLEAN.collapse, CLEAN.upper] },
  ],
};
const SUCURSALES: SourceSpec = {
  label: 'Sucursales', help: 'Listado de sucursales con su región. Hoja «Sucursales», títulos en la fila 1.', sheet: 'Sucursales',
  cols: [
    { header: 'sucursal', type: 'string', clean: [CLEAN.trim, CLEAN.collapse, CLEAN.upper] },
    { header: 'region', type: 'string' },
  ],
};
const CONS_FILES = { ventas: ['ventas_parte1.xlsx', 'ventas_parte2.xlsx', 'ventas_parte3.xlsx'].map(fxc), turnos: fxc('turnos.xlsx'), sucursales: fxc('sucursales.xlsx') };

const NAME = 'Ventas consolidadas E2E (demo)';
let createdId = '';
let draftId = '';
const a11yNotes: string[] = [];

test.describe.serial('Administrador - asistente de recetas', () => {
  test('(3) crea una receta con 3 fuentes, 2 cruces encadenados y resumen; guarda, prueba, publica', async ({ page }) => {
    test.setTimeout(240_000);
    await asUser(page, 'admin_demo');
    await page.goto('/admin/recetas');
    await expect(page.getByRole('heading', { level: 1 })).toContainText('Recetas del sector');
    a11yNotes.push(...(await expectNoSeriousA11y(page, 'listado admin')).map((x) => `listado:${x}`));
    await page.getByTestId('new-recipe').click();

    // --- Paso 1
    await expectStep(page, 1);
    await expect(page.getByTestId('next-button')).toHaveAttribute('aria-disabled', 'true'); // vacio: bloqueado
    await fillGeneral(page, NAME, 'Apila ventas, las cruza con turnos y sucursales y resume por región (demo).');
    a11yNotes.push(...(await expectNoSeriousA11y(page, 'paso 1')).map((x) => `p1:${x}`));
    await clickNext(page);
    await expectStep(page, 2);
    createdId = decodeURIComponent(page.url().split('/')[5] ?? '');
    expect(createdId).toMatch(/^[a-z][a-z0-9_]{2,63}$/);

    // --- Paso 2: fuentes
    await addSource(page, 0, VENTAS);
    await addSource(page, 1, TURNOS);
    await addSource(page, 2, SUCURSALES);
    a11yNotes.push(...(await expectNoSeriousA11y(page, 'paso 2')).map((x) => `p2:${x}`));
    await clickNext(page);
    await expectStep(page, 3);

    // --- Paso 3: combinaciones
    await expect(page.getByTestId('steps-empty')).toBeVisible();
    // 3.1 Ventas + Turnos, las 4 preguntas contestadas
    const s0 = await addStep(page, 'join', 0);
    await expect(page.getByTestId('next-button')).toHaveAttribute('aria-disabled', 'true'); // paso recien creado, sin contestar
    await fillJoin(s0, { name: 'Cruce con turnos', left: 'Ventas', right: 'Turnos', keys: ['operacion_id'] });
    await expect(page.getByTestId('join-summary-0')).toContainText('Ventas');
    // 3.2 Resultado + Sucursales: contesto 3 de las 4 preguntas
    const s1 = await addStep(page, 'join', 1);
    await fillJoin(s1, { name: 'Cruce con sucursales', left: 'Cruce con turnos', right: 'Sucursales', keys: ['sucursal'], skipQuestion: 'duplicate' });
    // 3.3 Resumir por región
    const s2 = await addStep(page, 'aggregate', 2);
    await setStepName(s2, 'Resumen por región');
    await s2.getByLabel('Qué usa como entrada').selectOption({ label: 'Cruce con sucursales' });
    const grp = s2.getByRole('group', { name: /Agrupar por/ });
    await grp.getByLabel('region', { exact: true }).check();
    await grp.getByLabel('canal', { exact: true }).check();
    await s2.getByTestId('measure-2-0').getByLabel(/Cálculo de la medición 1/).selectOption('count');
    await s2.getByTestId('measure-2-0').getByLabel('Nombre de la columna resultante').fill('cantidad_operaciones');
    await s2.getByRole('button', { name: 'Agregar medición' }).click();
    await s2.getByTestId('measure-2-1').getByLabel(/Cálculo de la medición 2/).selectOption('sum');
    await s2.getByTestId('measure-2-1').getByLabel(/^Columna/).selectOption({ label: 'importe' });
    await s2.getByTestId('measure-2-1').getByLabel('Nombre de la columna resultante').fill('importe_total');
    await page.getByLabel('Fuente cuyas filas se cuentan como procesadas').selectOption({ label: 'Ventas' });

    // Siguiente sigue BLOQUEADO mientras falte una sola pregunta, y dice cual.
    const next = page.getByTestId('next-button');
    await expect(next).toHaveAttribute('aria-disabled', 'true');
    const reasonBefore = await page.getByTestId('next-reason').innerText();
    expect(reasonBefore).toMatch(/repetid|duplicad|Cruce con sucursales|política|Elegí|falta/i);
    await next.click({ force: true }); // intento de avanzar: sigue en el paso 3 y lista que corregir
    await expectStep(page, 3);
    await expect(page.getByTestId('error-summary-step')).toBeVisible();
    await expect(page.getByTestId('error-summary-step')).toContainText(/Cruce con sucursales/);
    test.info().annotations.push({ type: 'motivo-bloqueo-siguiente', description: reasonBefore });
    a11yNotes.push(...(await expectNoSeriousA11y(page, 'paso 3 (con errores)')).map((x) => `p3e:${x}`));
    // Contesto la cuarta pregunta -> se habilita.
    await page.getByTestId('edit-step-1').click(); // el panel del cruce se habia cerrado al abrir el paso 3
    await answer(s1, 'duplicate');
    await expect(next).not.toHaveAttribute('aria-disabled', 'true');
    await expect(page.getByTestId('flow')).toContainText('Cruce con sucursales');
    a11yNotes.push(...(await expectNoSeriousA11y(page, 'paso 3')).map((x) => `p3:${x}`));
    await clickNext(page);

    // --- Paso 4: salidas
    await expectStep(page, 4);
    await page.getByLabel('Nombre base del archivo de reporte').fill('consolidado_e2e');
    await page.getByRole('radio', { name: 'Mostrar un texto' }).check();
    await addSheet(page, 0, 'Resumen por región', 'Resumen por región',
      [{ label: 'region' }, { label: 'canal' }, { label: 'cantidad_operaciones', format: 'Entero con miles (1.234)' }, { label: 'importe_total', format: 'Importe con miles y 2 decimales (1.234,50)' }]);
    await addSheet(page, 1, 'Detalle de operaciones', 'Cruce con sucursales',
      [{ label: 'operacion_id' }, { label: 'fecha', format: 'Fecha (31/12/2026)' }, { label: 'sucursal' }, { label: 'region' }, { label: 'canal' },
        { label: 'importe', format: 'Importe con miles y 2 decimales (1.234,50)' }, { label: 'archivo_origen' }], ['operacion_id']);
    a11yNotes.push(...(await expectNoSeriousA11y(page, 'paso 4')).map((x) => `p4:${x}`));
    await saveDraft(page);
    await clickNext(page);

    // --- Paso 5: revisar, probar, publicar
    await expectStep(page, 5);
    await expect(page.getByTestId('validation-state')).toContainText('La receta es válida');
    // Publicar deshabilitado con motivo visible hasta probar.
    await expect(page.getByTestId('publish-button')).toHaveAttribute('aria-disabled', 'true');
    await expect(page.getByTestId('publish-reason')).toContainText('Falta una prueba exitosa');
    await page.getByTestId('publish-button').click({ force: true });
    await expect(page.getByRole('dialog')).toHaveCount(0); // no abre confirmacion
    // Probar con los fixtures sinteticos.
    await uploadTestFiles(page, CONS_FILES);
    for (let i = 1; i <= 3; i++) await expect(page.getByTestId(`item-state-ventas-${i}`)).toContainText('Correcto');
    await expect(page.getByTestId('test-button')).not.toHaveAttribute('aria-disabled', 'true');
    a11yNotes.push(...(await expectNoSeriousA11y(page, 'paso 5')).map((x) => `p5:${x}`));
    await page.getByTestId('test-button').click();
    await expect(page.getByTestId('test-status')).toHaveAttribute('data-status', 'succeeded_with_warnings');
    const tj = page.getByTestId('test-joins');
    await expect(tj.getByTestId('join-line-cruce_con_turnos')).toContainText('12 emparejadas');
    await expect(tj.getByTestId('join-line-cruce_con_turnos')).toContainText('3 sin coincidencia');
    await expect(tj.getByTestId('join-line-cruce_con_sucursales')).toContainText('13 emparejadas');
    await expect(tj.getByTestId('join-line-cruce_con_sucursales')).toContainText('2 sin coincidencia');
    await expect(page.getByTestId('publish-button')).not.toHaveAttribute('aria-disabled', 'true');
    await expect(page.getByTestId('publish-reason')).toContainText('Podés publicar');
    await page.getByTestId('publish-button').click();
    await page.getByTestId('confirm-yes').click();
    await expect(page.getByTestId('published')).toContainText('publicada');
    expect(await page.locator('body').innerText()).not.toMatch(TECH);
    test.info().annotations.push({ type: 'axe-violaciones-menores', description: a11yNotes.join(' ; ') || 'ninguna' });
  });

  test('(3b) el operador ve la receta nueva en el catalogo, la ejecuta y obtiene las cifras esperadas', async ({ page }) => {
    test.setTimeout(120_000);
    expect(createdId).not.toBe('');
    await page.goto('/');
    await expect(page.getByTestId(`recipe-card-${createdId}`)).toContainText('Ventas consolidadas E2E');
    await page.getByTestId(`start-${createdId}`).click();
    await expect(page.getByTestId('step-heading')).toHaveText('Cargar archivos');
    await page.getByTestId('file-input-ventas').setInputFiles(CONS_FILES.ventas);
    await page.getByTestId('file-input-turnos').setInputFiles(CONS_FILES.turnos);
    await page.getByTestId('file-input-sucursales').setInputFiles(CONS_FILES.sucursales);
    for (let i = 1; i <= 3; i++) await expect(page.getByTestId(`item-state-ventas-${i}`)).toContainText('Correcto');
    await page.getByTestId('continue-button').click();
    await page.getByTestId('process-button').click();
    await expect(page.getByTestId('result-title')).toHaveAttribute('data-status', 'succeeded_with_warnings');
    await expect(page.getByTestId('metric-processed')).toHaveText(/^15\b/);
    await expect(page.getByTestId('join-line-cruce_con_turnos')).toContainText('12 emparejadas, 3 sin coincidencia');
    await expect(page.getByTestId('join-line-cruce_con_sucursales')).toContainText('13 emparejadas, 2 sin coincidencia');
    expect(await page.locator('body').innerText()).not.toMatch(TECH);
    const rep = await downloadBy(page, 'download-report');
    const wb = readXlsx(rep.buf);
    const det = wb['Detalle de operaciones']!;
    expect(det).toHaveLength(16);
    expect(det.slice(1).reduce((a, r) => a + Number(r[5]), 0)).toBeCloseTo(8288.45, 2);
    const res = wb['Resumen por región']!;
    expect(res.slice(1).reduce((a, r) => a + Number(r[2]), 0)).toBe(15);
    expect(res.slice(1).reduce((a, r) => a + Number(r[3]), 0)).toBeCloseTo(8288.45, 2);
    expect(res.slice(1).map((r) => `${r[0]}|${r[1]}|${r[2]}|${Number(r[3]).toFixed(2)}`).sort()).toEqual([
      'Centro|PRESENCIAL|1|45.45', 'Centro|Sin dato|1|60.00', 'Centro|TELEFONICO|1|150.00', 'Centro|WEB|1|1000.00',
      'Norte|PRESENCIAL|2|3200.25', 'Norte|Sin dato|1|80.00', 'Norte|WEB|2|1501.00',
      'Sin dato|Sin dato|1|10.10', 'Sin dato|TELEFONICO|1|90.90',
      'Sur|PRESENCIAL|1|400.00', 'Sur|TELEFONICO|1|250.75', 'Sur|WEB|2|1500.00',
    ].sort());
    expect(det.slice(1).map((r) => String(r[6]))).toContain('3'); // archivo_origen presente
  });

  test('(4) editar un borrador despues de probarlo vuelve a deshabilitar Publicar', async ({ page }) => {
    test.setTimeout(120_000);
    await asUser(page, 'admin_demo');
    expect(createdId).not.toBe('');
    // Borrador de partida: «Crear nueva versión» de la receta publicada en (3). La publicada no se toca.
    await page.goto('/admin/recetas');
    const card = page.getByTestId(`admin-recipe-${createdId}`);
    await card.getByRole('button', { name: /Crear nueva versión/ }).click();
    await expect(page.getByTestId('step-title')).toBeVisible();
    await expect(page.getByText('Borrador v2')).toBeVisible();
    await page.getByTestId('go-step-5').click();
    draftId = createdId;
    await expectStep(page, 5);
    await expect(page.getByTestId('publish-button')).toHaveAttribute('aria-disabled', 'true');
    await expect(page.getByTestId('validation-state')).toContainText('La receta es válida');
    await uploadTestFiles(page, CONS_FILES);
    for (let i = 1; i <= 3; i++) await expect(page.getByTestId(`item-state-ventas-${i}`)).toContainText('Correcto');
    await expect(page.getByTestId('test-button')).not.toHaveAttribute('aria-disabled', 'true');
    await page.getByTestId('test-button').click();
    await expect(page.getByTestId('test-status')).toHaveAttribute('data-status', 'succeeded_with_warnings');
    await expect(page.getByTestId('publish-button')).not.toHaveAttribute('aria-disabled', 'true');
    await expect(page.getByTestId('publish-reason')).toContainText('Podés publicar');

    // Cambio algo (ayuda de la fuente de turnos) y guardo.
    await page.getByTestId('go-step-2').click();
    await expectStep(page, 2);
    await page.getByTestId('source-card-1').getByLabel('Ayuda para el operador').fill('Texto de ayuda modificado después de probar.');
    await saveDraft(page);
    await page.getByTestId('go-step-5').click();
    await expectStep(page, 5);
    await expect(page.getByTestId('publish-button')).toHaveAttribute('aria-disabled', 'true');
    await expect(page.getByTestId('publish-reason')).toContainText('Si cambiás algo tendrás que volver a probar');
    await expect(page.getByTestId('test-stale')).toBeVisible();
    await page.getByTestId('publish-button').click({ force: true });
    await expect(page.getByRole('dialog')).toHaveCount(0);
    // Y el backend tampoco lo permite (no alcanza con deshabilitar el boton).
    const pub = await apiCall(page, 'admin_demo', 'POST', `/admin/recipes/${draftId}/versions/2/publish`);
    expect(pub.status).toBe(409);
    expect(JSON.stringify(pub.body)).toContain('PUBLISH_REQUIREMENTS_NOT_MET');
    // Probar de nuevo con la version actual lo habilita. Tras editar, la zona de prueba debe arrancar limpia: los archivos
    // cargados contra la definicion anterior ya no sirven (el backend los rechaza con RECIPE_VERSION_MISMATCH).
    const stale = await page.locator('[data-testid^="item-ventas-"][data-state]').count()
      + (await page.getByTestId('file-turnos').count()) + (await page.getByTestId('file-sucursales').count());
    test.info().annotations.push({ type: 'archivos-viejos-en-zona-de-prueba-tras-editar', description: String(stale) });
    // HALLAZGO: si quedaron archivos viejos (stale > 0) el primer intento falla con un mensaje claro y la zona se vacia;
    // la prueba sigue por el camino de recuperacion (volver a cargar). Con zona limpia (stale == 0) no hay error.
    if (stale === 0) await uploadTestFiles(page, CONS_FILES);
    else {
      await page.getByTestId('test-button').click();
      await expect(page.getByTestId('test-error')).toContainText('volvé a cargar los archivos de prueba');
      await expect(page.getByTestId('state-turnos')).toContainText('Falta cargar');
      await uploadTestFiles(page, CONS_FILES);
    }
    for (let i = 1; i <= 3; i++) await expect(page.getByTestId(`item-state-ventas-${i}`)).toContainText('Correcto');
    await expect(page.getByTestId('test-button')).not.toHaveAttribute('aria-disabled', 'true');
    await page.getByTestId('test-button').click();
    await expect(page.getByTestId('publish-reason')).toContainText('Podés publicar');
    await expect(page.getByTestId('publish-button')).not.toHaveAttribute('aria-disabled', 'true');
  });

  test('(5) seguridad en la UI: auditor sin Recetas, operador autor (ADR-0017) y aislamiento entre sectores', async ({ page, browser }) => {
    // Auditor del sector demo: no crea recetas.
    await asUser(page, 'auditor_demo');
    await page.goto('/');
    await expect(page.getByRole('navigation', { name: 'Navegación principal' }).getByRole('link', { name: 'Historial' })).toBeVisible();
    await expect(page.getByRole('link', { name: 'Recetas' })).toHaveCount(0);
    await page.goto('/admin/recetas');
    await expect(page.getByRole('heading', { name: 'No tenés permiso para esta sección' })).toBeVisible();
    await expect(page.getByTestId(`admin-recipe-${createdId}`)).toHaveCount(0);
    await expect(page.getByTestId('new-recipe')).toHaveCount(0);
    expect(await page.locator('main').innerText()).not.toContain('Ventas consolidadas');
    await page.goto(`/admin/recetas/${createdId}/versiones/1/editar`);
    await expect(page.getByRole('heading', { name: 'No tenés permiso para esta sección' })).toBeVisible();
    // Backend: 403 al auditor aunque se salte la UI.
    expect((await apiCall(page, 'auditor_demo', 'GET', '/admin/recipes')).status).toBe(403);
    expect((await apiCall(page, 'auditor_demo', 'GET', `/admin/recipes/${createdId}/versions/1`)).status).toBe(403);
    expect((await apiCall(page, 'auditor_demo', 'POST', '/admin/recipes/validate', { definition: {} })).status).toBe(403);
    // El operador del mismo sector sí accede a las recetas del sector.
    await page.unroute('**/api/**');
    await page.goto('/');
    await expect(page.getByRole('link', { name: 'Recetas' })).toHaveAttribute('href', '/admin/recetas');
    expect((await apiCall(page, 'op_demo', 'GET', '/admin/recipes')).status).toBe(200);
    // Un operador ve la version publicada (v1) y nunca el borrador v2 de la misma receta.
    const opList = await apiCall(page, 'op_demo', 'GET', '/recipes');
    expect(JSON.stringify(opList.body)).toContain(createdId);
    const opDetail = await apiCall(page, 'op_demo', 'GET', `/recipes/${createdId}`);
    expect(opDetail.status).toBe(200);
    expect(opDetail.body.version).toBe(1);
    expect((await apiCall(page, 'op_demo', 'GET', `/recipes/${createdId}?version=2`)).status).toBeGreaterThanOrEqual(400);

    // Admin de OTRO sector.
    const ctx = await browser.newContext({ baseURL: 'http://localhost:5173', locale: 'es-AR' });
    const other = await ctx.newPage();
    await asUser(other, 'admin_otro_sector');
    await other.goto('/admin/recetas');
    await expect(other.getByRole('heading', { level: 1 })).toContainText('Recetas del sector');
    await expect(other.getByTestId('admin-empty')).toBeVisible(); // ninguna receta de demo_comercial
    await expect(other.getByTestId(`admin-recipe-${createdId}`)).toHaveCount(0);
    await expect(other.getByTestId('admin-recipe-demo_consolidado')).toHaveCount(0);
    expect(await other.locator('main').innerText()).not.toContain('Ventas consolidadas');
    for (const [id, v] of [[createdId, 1], [createdId, 2], ['demo_consolidado', 1]] as const) {
      expect((await apiCall(other, 'admin_otro_sector', 'GET', `/admin/recipes/${id}/versions/${v}`)).status, `GET ${id}`).toBe(404);
      expect((await apiCall(other, 'admin_otro_sector', 'PUT', `/admin/recipes/${id}/versions/${v}`, { definition: { recipe_id: id } })).status, `PUT ${id}`).toBeGreaterThanOrEqual(400);
      expect((await apiCall(other, 'admin_otro_sector', 'POST', `/admin/recipes/${id}/versions/${v}/publish`)).status, `publish ${id}`).toBe(404);
      expect((await apiCall(other, 'admin_otro_sector', 'DELETE', `/admin/recipes/${id}/versions/${v}`)).status, `DELETE ${id}`).toBe(404);
      expect((await apiCall(other, 'admin_otro_sector', 'POST', `/admin/recipes/${id}/versions`)).status, `newversion ${id}`).toBe(404);
    }
    // Por la UI: abrir directamente el editor de una receta ajena no muestra nada de ella.
    await other.goto(`/admin/recetas/${createdId}/versiones/1/editar`);
    await expect(other.getByText('No pudimos abrir la receta')).toBeVisible();
    expect(await other.locator('main').innerText()).not.toContain('Ventas consolidadas');
    // Catalogo del operador de otro sector: no ve la receta publicada (404).
    expect((await apiCall(other, 'op_otro_sector', 'GET', `/recipes/${createdId}`)).status).toBe(404);
    const otherCatalog = await apiCall(other, 'op_otro_sector', 'GET', '/recipes');
    expect(JSON.stringify(otherCatalog.body)).not.toContain(createdId);
    // Tampoco puede ejecutarla ni consultar ejecuciones ajenas.
    const exs = await apiCall(page, 'op_demo', 'GET', '/executions?page_size=1');
    const someId = (exs.body.items ?? exs.body)[0]?.execution_id as string;
    expect(someId).toBeTruthy();
    expect((await apiCall(other, 'op_otro_sector', 'GET', `/executions/${someId}`)).status).toBe(404);
    await ctx.close();
  });

  test('(4b) un borrador copiado de una receta semilla (columnas sin «título») se abre en el asistente sin errores falsos (regresión H1)', async ({ page }) => {
    await asUser(page, 'admin_demo');
    const def = JSON.parse(readFileSync(path.resolve(FIX_CONS, '../../../recipes/examples/demo_consolidado.json'), 'utf8'));
    def.recipe_id = 'borrador_e2e_semilla'; def.display_name = 'Borrador E2E desde semilla (demo)'; delete def.sector; delete def.version;
    const created = await apiCall(page, 'admin_demo', 'POST', '/admin/recipes', { definition: def });
    expect(created.status, JSON.stringify(created.body)).toBe(201);
    expect(created.body.validation.valid, 'el backend la considera valida').toBe(true);
    await page.goto('/admin/recetas/borrador_e2e_semilla/versiones/1/editar');
    await page.getByTestId('go-step-5').click();
    await expect(page.getByTestId('validation-state')).toContainText('La receta es válida');
  });

  test('(6) Apilar: la validacion en vivo marca estructuras distintas y se corrige; el reporte apila en orden', async ({ page }) => {
    test.setTimeout(180_000);
    await asUser(page, 'admin_demo');
    const cols = [{ header: 'operacion_id', type: 'string' as const }, { header: 'sucursal', type: 'string' as const }];
    const A: SourceSpec = { label: 'Ventas parte A', help: 'Primera parte de ventas (demo).', sheet: 'Ventas', cols };
    const B: SourceSpec = { label: 'Ventas parte B', help: 'Segunda parte de ventas (demo).', sheet: 'Ventas', cols: [...cols, { header: 'nota', type: 'string' }] };
    await page.goto('/admin/recetas/nueva');
    await fillGeneral(page, 'Apilado E2E (demo)', 'Apila dos exportaciones de igual estructura (demo).');
    await clickNext(page);
    const id = decodeURIComponent(page.url().split('/')[5] ?? '');
    await addSource(page, 0, A);
    await addSource(page, 1, B);
    await clickNext(page);
    await expectStep(page, 3);
    const u = await addStep(page, 'union', 0);
    await setStepName(u, 'Todas las ventas');
    await u.getByLabel('Agregar a la lista').selectOption({ label: 'Ventas parte A' });
    await u.getByLabel('Agregar a la lista').selectOption({ label: 'Ventas parte B' });
    await page.getByLabel('Fuente cuyas filas se cuentan como procesadas').selectOption({ label: 'Ventas parte A' });
    await expect(page.getByTestId('union-list-0')).toContainText('Ventas parte B');
    await page.getByLabel('Agregar una columna con el origen de cada fila').check();
    // Con estructuras distintas el paso 3 ya bloquea Siguiente aunque falten las salidas (H5 corregido).
    const next = page.getByTestId('next-button');
    await expect(next).toHaveAttribute('aria-disabled', 'true');
    await expect(page.getByTestId('next-reason')).toContainText('nota');
    await expect(page.getByTestId('step-0')).toContainText('error');
    await expect(page.getByTestId('step-0')).not.toContainText('Sin errores');
    const msg = await page.getByTestId('next-reason').innerText();
    test.info().annotations.push({ type: 'mensaje-estructuras-distintas', description: msg });
    expect(msg).toMatch(/Ventas parte A|Ventas parte B|Todas las ventas/);
    expect(msg).not.toMatch(TECH);
    expect(msg).not.toMatch(/El campo «/);
    await next.click({ force: true });
    await expectStep(page, 3);
    await expect(page.getByTestId('error-summary-step')).toContainText('nota');
    a11yNotes.push(...(await expectNoSeriousA11y(page, 'paso 3 apilar con error')).map((x) => `p3u:${x}`));

    // Corrijo: quito la columna que sobra en la fuente B -> el error desaparece y sigo hasta las salidas.
    await page.getByTestId('go-step-2').click();
    await page.getByRole('button', { name: /Quitar columna “nota”/ }).click();
    await page.getByTestId('go-step-3').click();
    await expect(next).not.toHaveAttribute('aria-disabled', 'true');
    await expect(page.getByTestId('step-0')).toContainText(/Sin errores|Revisión parcial/); // parcial: aún faltan las salidas
    await expect(page.getByTestId('step-0')).not.toContainText(/\d+ errores?/);
    await page.getByTestId('edit-step-0').click();
    await page.getByLabel('Agregar una columna con el origen de cada fila').check();
    a11yNotes.push(...(await expectNoSeriousA11y(page, 'paso 3 apilar')).map((x) => `p3u2:${x}`));
    await clickNext(page);
    await expectStep(page, 4);
    await page.getByLabel('Nombre base del archivo de reporte').fill('apilado_e2e');
    await page.getByRole('radio', { name: 'Dejar la celda en blanco' }).check();
    await addSheet(page, 0, 'Todas', 'Todas las ventas', [{ label: 'operacion_id' }, { label: 'sucursal' }, { label: 'origen' }]);
    await page.getByTestId('go-step-5').click();
    await expectStep(page, 5);
    await expect(page.getByTestId('validation-state')).toContainText('La receta es válida');
    await uploadTestFiles(page, { ventas_parte_a: fxc('ventas_parte1.xlsx'), ventas_parte_b: fxc('ventas_parte2.xlsx') });
    await expect(page.getByTestId('test-button')).not.toHaveAttribute('aria-disabled', 'true');
    await page.getByTestId('test-button').click();
    await expect(page.getByTestId('test-status')).toHaveAttribute('data-status', /succeeded/);
    const [dl] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Descargar reporte de la prueba' }).click()]);
    const wb = readXlsx(readFileSync(await dl.path()));
    const all = wb['Todas']!;
    expect(all[0]).toEqual(['operacion_id', 'sucursal', 'origen']);
    expect(all.slice(1).map((r) => r[0])).toEqual([
      'OP-100001', 'OP-100002', 'OP-100003', 'OP-100004', 'OP-100005', 'OP-200001', 'OP-200002', 'OP-200003', 'OP-200004', 'OP-200005',
    ]); // 5 + 5, en el orden de la lista, sin deduplicar ni perder filas
    expect(all.slice(1).map((r) => r[2])).toEqual([...Array(5).fill('ventas_parte_a'), ...Array(5).fill('ventas_parte_b')]);
    test.info().annotations.push({ type: 'receta-apilar', description: id });
  });
});
