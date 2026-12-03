import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, type Page } from '@playwright/test';

export const FIX = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../fixtures/synthetic/demo_prestamos');
export const fx = (name: string) => path.join(FIX, name);
export const RECIPE = 'demo_prestamos';
// Texto tecnico que nunca debe verse en pantalla (CLAUDE.md §2).
export const TECH = /\b(join|dataframe|exception|traceback|polars|stack ?trace|sqlalchemy)\b/i;

export async function startWizard(page: Page) {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: '¿Qué proceso necesitás realizar?' })).toBeVisible();
  await page.getByTestId(`start-${RECIPE}`).click();
  await expect(page.getByTestId('step-heading')).toHaveText('Cargar archivos');
}

export async function upload(page: Page, source: 'ventas' | 'turnos', file: string) {
  await page.getByTestId(`file-input-${source}`).setInputFiles(fx(file));
}

export async function uploadOk(page: Page) {
  await upload(page, 'ventas', 'ventas_ok.xlsx');
  await upload(page, 'turnos', 'turnos_ok.xlsx');
  await expect(page.getByTestId('state-ventas')).toContainText(/Cargado|correcto/i);
  await expect(page.getByTestId('state-turnos')).toContainText(/Cargado|correcto/i);
}

/** Pagina y devuelve la ejecucion mas reciente via API (misma sesion de desarrollo: op_demo). */
export async function listExecutions(page: Page) {
  const res = await page.request.get('http://localhost:5173/api/v1/executions?page_size=100', {
    headers: { 'X-Dev-User': 'op_demo' },
  });
  expect(res.ok()).toBeTruthy();
  const body = await res.json();
  return (body.items ?? body) as Array<{ execution_id: string; status: string }>;
}

// ---------------------------------------------------------------------------
// Utilidades agregadas para los E2E de administracion y multi-archivo.
// ---------------------------------------------------------------------------
import { execFileSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import os from 'node:os';

export const FIX_CONS = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../fixtures/synthetic/demo_consolidado');
export const fxc = (name: string) => path.join(FIX_CONS, name);
export type DevUser = 'op_demo' | 'admin_demo' | 'admin_otro_sector' | 'op_otro_sector' | 'auditor_demo';

/**
 * Cambia la identidad de desarrollo de la pagina: el build de Vite fija VITE_DEV_USER=op_demo, asi que se
 * reescribe el header X-Dev-User de cada llamada a /api. Elegido por ser lo mas simple (un solo servidor Vite).
 */
export async function asUser(page: Page, user: DevUser) {
  await page.route('**/api/**', (route) => route.continue({ headers: { ...route.request().headers(), 'x-dev-user': user } }));
}

/** Llamada directa a la API (sin pasar por la UI) con una identidad de desarrollo. */
export async function apiCall(page: Page, user: DevUser, method: 'GET' | 'POST' | 'PUT' | 'DELETE', url: string, data?: unknown) {
  const res = await page.request.fetch(`http://localhost:5173/api/v1${url}`, {
    method, headers: { 'X-Dev-User': user }, data: data as never,
  });
  let body: any = null;
  try { body = await res.json(); } catch { /* sin cuerpo */ }
  return { status: res.status(), body };
}

/**
 * Lee un .xlsx sin dependencias nuevas: descomprime con `unzip -p` (presente en el entorno Linux) y parsea el XML minimo.
 * Devuelve {nombreHoja: filas[][]} con celdas string | number | null. Fechas llegan como numero de serie de Excel.
 */
export function readXlsx(buf: Buffer): Record<string, (string | number | null)[][]> {
  const dir = mkdtempSync(path.join(os.tmpdir(), 'pf-xlsx-'));
  const file = path.join(dir, 'f.xlsx');
  try {
    writeFileSync(file, buf);
    const z = (p: string) => { try { return execFileSync('unzip', ['-p', file, p], { encoding: 'utf8', maxBuffer: 64 * 1024 * 1024, stdio: ['ignore', 'pipe', 'ignore'] }); } catch { return ''; } };
    const unesc = (s: string) => s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&amp;/g, '&');
    const shared: string[] = [...z('xl/sharedStrings.xml').matchAll(/<si>([\s\S]*?)<\/si>/g)]
      .map((m) => unesc([...m[1]!.matchAll(/<t[^>]*>([\s\S]*?)<\/t>/g)].map((t) => t[1]).join('')));
    const rels = new Map([...z('xl/_rels/workbook.xml.rels').matchAll(/<Relationship\b[^>]*>/g)].map((m) => {
      const id = /\bId="([^"]+)"/.exec(m[0])?.[1] ?? ''; const target = /\bTarget="([^"]+)"/.exec(m[0])?.[1] ?? '';
      return [id, target.replace(/^\/?(xl\/)?/, 'xl/')] as const;
    }));
    const out: Record<string, (string | number | null)[][]> = {};
    for (const s of z('xl/workbook.xml').matchAll(/<sheet\b[^>]*>/g)) {
      const name = unesc(/\bname="([^"]*)"/.exec(s[0])?.[1] ?? '');
      const rid = /\br:id="([^"]+)"/.exec(s[0])?.[1] ?? '';
      const xml = z(rels.get(rid) ?? '');
      const rows: (string | number | null)[][] = [];
      for (const r of xml.matchAll(/<row\b[^>]*>([\s\S]*?)<\/row>/g)) {
        const row: (string | number | null)[] = [];
        for (const c of r[1]!.matchAll(/<c\b([^>]*?)(?:\/>|>([\s\S]*?)<\/c>)/g)) {
          const ref = /\br="([A-Z]+)\d+"/.exec(c[1]!)?.[1] ?? 'A';
          const col = [...ref].reduce((a, ch) => a * 26 + ch.charCodeAt(0) - 64, 0) - 1;
          const t = /\bt="([^"]+)"/.exec(c[1]!)?.[1];
          const body = c[2] ?? '';
          const v = /<v>([\s\S]*?)<\/v>/.exec(body)?.[1];
          let val: string | number | null = null;
          if (t === 's' && v !== undefined) val = shared[Number(v)] ?? null;
          else if (t === 'inlineStr') val = unesc([...body.matchAll(/<t[^>]*>([\s\S]*?)<\/t>/g)].map((x) => x[1]).join(''));
          else if (t === 'str' && v !== undefined) val = unesc(v);
          else if (v !== undefined) val = Number(v);
          while (row.length < col) row.push(null);
          row[col] = val;
        }
        rows.push(row);
      }
      out[name] = rows;
    }
    return out;
  } finally { rmSync(dir, { recursive: true, force: true }); }
}

/** Serial de Excel a ISO (yyyy-mm-dd). */
export const excelDate = (n: number) => new Date(Date.UTC(1899, 11, 30) + n * 86400000).toISOString().slice(0, 10);

/** Descarga con click y devuelve nombre y bytes. */
export async function downloadBy(page: Page, testId: string) {
  const [dl] = await Promise.all([page.waitForEvent('download'), page.getByTestId(testId).click()]);
  const { readFileSync } = await import('node:fs');
  return { name: dl.suggestedFilename(), buf: readFileSync(await dl.path()) };
}
