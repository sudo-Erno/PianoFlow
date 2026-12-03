import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { ReviewStep } from '../src/features/executions/ReviewStep';
import { RECIPE, makeUpload } from './helpers';

const BLOCK = { code: 'MISSING_COLUMNS', severity: 'blocking' as const, input_id: 'turnos', step_id: null, column: null, row_ref: null, count: 1, params: { columns: ['canal'] } };

describe('ReviewStep con bloqueos', () => {
  it('«Procesar archivos» queda aria-disabled, muestra el motivo y no envía', async () => {
    const onSubmit = vi.fn();
    render(
      <ReviewStep
        recipe={RECIPE}
        uploads={{ ventas: [makeUpload('ventas', 'valid')], turnos: [makeUpload('turnos', 'invalid', [BLOCK])] }}
        submitting={false} submitError={null} onBack={() => {}} onReplace={() => {}} onSubmit={onSubmit}
      />,
    );
    const btn = screen.getByRole('button', { name: 'Procesar archivos' });
    expect(btn).toHaveAttribute('aria-disabled', 'true');
    expect(btn).toHaveAccessibleDescription(/Hay 1 bloqueo para resolver antes de procesar/);
    expect(screen.getByTestId('review-summary')).toHaveTextContent('1 bloqueo · 0 advertencias · 1 archivo correcto');
    expect(screen.getByTestId('review-turnos')).toHaveTextContent('Falta la columna “canal”');
    await userEvent.click(btn);
    expect(onSubmit).not.toHaveBeenCalled();
    btn.focus();
    expect(btn).toHaveFocus(); // enfocable por teclado
  });

  it('sin bloqueos permite procesar', async () => {
    const onSubmit = vi.fn();
    render(
      <ReviewStep recipe={RECIPE} uploads={{ ventas: [makeUpload('ventas', 'valid')], turnos: [makeUpload('turnos', 'valid')] }}
        submitting={false} submitError={null} onBack={() => {}} onReplace={() => {}} onSubmit={onSubmit} />,
    );
    await userEvent.click(screen.getByRole('button', { name: 'Procesar archivos' }));
    expect(onSubmit).toHaveBeenCalledTimes(1);
  });
});
