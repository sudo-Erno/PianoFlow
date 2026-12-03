import type { ReactNode } from 'react';

export type Tone = 'success' | 'warning' | 'error' | 'info' | 'neutral';
const ICON: Record<Tone, string> = { success: '✔', warning: '⚠', error: '✖', info: 'ℹ', neutral: '•' };
const LABEL: Record<Tone, string> = { success: 'Correcto', warning: 'Advertencia', error: 'Error', info: 'Información', neutral: 'Aviso' };

interface Props {
  tone: Tone;
  title?: string;
  children?: ReactNode;
  /** role="alert" solo para errores tras una acción del usuario. */
  assertive?: boolean;
  testId?: string;
  id?: string;
}

export function Alert({ tone, title, children, assertive, testId, id }: Props) {
  return (
    <div className={`alert tone-${tone}`} role={assertive ? 'alert' : undefined} data-testid={testId} id={id}>
      <span aria-hidden="true">{ICON[tone]}</span>
      <div>
        <p className="alert-title">
          <span className="visually-hidden">{LABEL[tone]}: </span>
          {title}
        </p>
        {children}
      </div>
    </div>
  );
}
