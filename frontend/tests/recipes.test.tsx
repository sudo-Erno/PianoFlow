import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ME, RECIPE_ITEM, RECIPE_ITEM_2, jsonResponse, mockApi, renderApp } from './helpers';

afterEach(() => vi.unstubAllGlobals());

describe('Catálogo de procesos', () => {
  it('muestra título, usuario/sector, tarjetas con Iniciar y última ejecución', async () => {
    mockApi({ 'GET /me': () => jsonResponse(ME), 'GET /recipes': () => jsonResponse({ items: [RECIPE_ITEM, RECIPE_ITEM_2] }) });
    renderApp('/');
    expect(screen.getByRole('heading', { name: '¿Qué proceso necesitás realizar?' })).toBeInTheDocument();
    expect(screen.getByTestId('recipes-loading')).toHaveTextContent('Cargando procesos…');
    const card = await screen.findByTestId('recipe-card-demo_prestamos');
    expect(within(card).getByRole('link', { name: /Iniciar/ })).toHaveAttribute('href', '/procesos/demo_prestamos');
    expect(card).toHaveTextContent('Terminado con observaciones');
    expect(screen.getByTestId('recipe-card-demo_referidos')).toHaveTextContent('Todavía no ejecutaste este proceso');
    expect(await screen.findByTestId('user-info')).toHaveTextContent('Comercial (demo)');
    expect(screen.getByTestId('user-info')).toHaveTextContent('Operadora Demo');
    expect(screen.getByTestId('dev-banner')).toBeInTheDocument();
  });

  it('busca sin distinguir acentos y mayúsculas; muestra estado sin resultados', async () => {
    mockApi({ 'GET /me': () => jsonResponse(ME), 'GET /recipes': () => jsonResponse({ items: [RECIPE_ITEM, RECIPE_ITEM_2] }) });
    renderApp('/');
    const box = await screen.findByLabelText('Buscar proceso');
    await userEvent.type(box, 'PRESTAMOS');
    expect(screen.getByTestId('recipe-card-demo_prestamos')).toBeInTheDocument();
    expect(screen.queryByTestId('recipe-card-demo_referidos')).not.toBeInTheDocument();
    await userEvent.clear(box);
    await userEvent.type(box, 'xyz');
    expect(screen.getByTestId('recipes-no-results')).toHaveTextContent('No encontramos procesos con “xyz”');
    await userEvent.click(screen.getByRole('button', { name: 'Borrar búsqueda' }));
    expect(screen.getByTestId('recipe-card-demo_referidos')).toBeInTheDocument();
  });

  it('estado vacío y error de red con texto accionable', async () => {
    mockApi({ 'GET /me': () => jsonResponse(ME), 'GET /recipes': () => jsonResponse({ items: [] }) });
    const { unmount } = renderApp('/');
    expect(await screen.findByTestId('recipes-empty')).toHaveTextContent('Pedí acceso a tu responsable de sector.');
    unmount();
    vi.stubGlobal('fetch', vi.fn(async (url: string) => { if (url.endsWith('/me')) return jsonResponse(ME); throw new TypeError('fail'); }));
    renderApp('/');
    expect(await screen.findByText(/No hay conexión con PianoFlow/)).toBeInTheDocument();
  });

  it('envía X-Dev-User solo si VITE_DEV_USER está definida', async () => {
    vi.stubEnv('VITE_DEV_USER', 'op_demo');
    const m = mockApi({ 'GET /me': () => jsonResponse(ME), 'GET /recipes': () => jsonResponse({ items: [] }) });
    renderApp('/');
    await screen.findByTestId('recipes-empty');
    expect((m.calls[0]?.init.headers as Record<string, string>)['X-Dev-User']).toBe('op_demo');
    vi.unstubAllEnvs();
  });
});
