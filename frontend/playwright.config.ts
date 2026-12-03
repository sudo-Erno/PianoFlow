import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig, devices } from '@playwright/test';

// Entorno E2E aislado: SQLite y almacenamiento en un directorio temporal que se recrea en cada corrida.
// Solo datos sinteticos. Auth simulada (X-Dev-User) unicamente por configuracion explicita de desarrollo.
const HERE = path.dirname(fileURLToPath(import.meta.url));
const TMP = path.join(os.tmpdir(), 'pianoflow-e2e');
const BACKEND = path.resolve(HERE, '../backend');
const RECIPES = path.resolve(HERE, '../recipes/examples');

export default defineConfig({
  testDir: './e2e',
  testMatch: '**/*.e2e.ts', // evita que vitest recoja estos archivos
  timeout: 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [['list'], ['json', { outputFile: 'test-results/report.json' }]],
  use: { baseURL: 'http://localhost:5173', locale: 'es-AR', trace: 'retain-on-failure', actionTimeout: 15_000, screenshot: 'only-on-failure' },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: [
    {
      command: `rm -rf "${TMP}" && mkdir -p "${TMP}/storage" && uv run uvicorn app.main:app --host 127.0.0.1 --port 8000`,
      cwd: BACKEND,
      url: 'http://127.0.0.1:8000/api/v1/health',
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        PIANOFLOW_ENV: 'development',
        PIANOFLOW_DEV_AUTH: 'true',
        PIANOFLOW_JOB_BACKEND: 'thread',
        // Los E2E acumulan cargas sin usar (flujos abandonados a proposito, 11 archivos para TOO_MANY_FILES): se sube el tope
        // por usuario (default 20) solo en este entorno aislado. El limite en si se prueba en los tests de backend.
        PIANOFLOW_MAX_ACTIVE_UPLOADS_PER_USER: '200',
        DATABASE_URL: `sqlite:///${TMP}/e2e.db`,
        PIANOFLOW_STORAGE_DIR: `${TMP}/storage`,
        PIANOFLOW_RECIPES_DIR: RECIPES,
      },
    },
    {
      command: 'npx vite --host localhost --port 5173 --strictPort',
      url: 'http://localhost:5173',
      reuseExistingServer: false,
      timeout: 60_000,
      env: { VITE_DEV_USER: 'op_demo' },
    },
  ],
});
