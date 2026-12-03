import { screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { clearDraft, getDraft, newKey } from '../src/lib/drafts';
import { ME, jsonResponse, mockApi, renderApp } from './helpers';

afterEach(() => { vi.unstubAllGlobals(); vi.unstubAllEnvs(); sessionStorage.clear(); });

async function headersSent() {
  const m = mockApi({ 'GET /me': () => jsonResponse(ME), 'GET /recipes': () => jsonResponse({ items: [] }) });
  renderApp('/');
  await screen.findByTestId('recipes-empty');
  return m.calls[0]?.init.headers as Record<string, string>;
}

describe('X-Dev-User', () => {
  it('no se envía en producción aunque VITE_DEV_USER esté definida', async () => {
    vi.stubEnv('DEV', false); vi.stubEnv('VITE_DEV_USER', 'op_demo');
    expect(await headersSent()).not.toHaveProperty('X-Dev-User');
  });
  it('se envía con VITE_DEV_AUTH=true', async () => {
    vi.stubEnv('DEV', false); vi.stubEnv('VITE_DEV_USER', 'op_demo'); vi.stubEnv('VITE_DEV_AUTH', 'true');
    expect(await headersSent()).toHaveProperty('X-Dev-User', 'op_demo');
  });
  it('no se envía en dev si VITE_DEV_USER no está definida', async () => {
    vi.stubEnv('VITE_DEV_USER', '');
    expect(await headersSent()).not.toHaveProperty('X-Dev-User');
  });
});

describe('Borradores y claves', () => {
  it('un 401 limpia todos los borradores', async () => {
    getDraft('r1').idempotencyKey = 'k';
    mockApi({ 'GET /me': () => jsonResponse({ error: { code: 'UNAUTHENTICATED' } }, 401) });
    renderApp('/');
    await screen.findByText(/Tu sesión venció/);
    expect(getDraft('r1').idempotencyKey).toBeNull();
    clearDraft('r1');
  });
  it('un /me con otro usuario limpia los borradores', async () => {
    sessionStorage.setItem('pf_uid', 'otro');
    getDraft('r2').idempotencyKey = 'k';
    mockApi({ 'GET /me': () => jsonResponse(ME), 'GET /recipes': () => jsonResponse({ items: [] }) });
    renderApp('/');
    await screen.findByTestId('recipes-empty');
    expect(getDraft('r2').idempotencyKey).toBeNull();
    clearDraft('r2');
  });
  it('newKey usa getRandomValues si falta randomUUID y falla cerrado sin crypto', () => {
    vi.stubGlobal('crypto', { getRandomValues: (a: Uint8Array) => a.fill(7) });
    expect(newKey()).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
    vi.stubGlobal('crypto', undefined);
    expect(() => newKey()).toThrow(/generación segura/);
  });
});
