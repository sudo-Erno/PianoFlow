import type { ExecutionStatus } from '../api/types';

export interface StatusInfo { label: string; icon: string; tone: 'info' | 'success' | 'warning' | 'error' | 'neutral' }

export const STATUS: Record<ExecutionStatus, StatusInfo> = {
  queued: { label: 'En espera', icon: '…', tone: 'info' },
  running: { label: 'Procesando', icon: '●', tone: 'info' },
  succeeded: { label: 'Terminado', icon: '✔', tone: 'success' },
  succeeded_with_warnings: { label: 'Terminado con observaciones', icon: '⚠', tone: 'warning' },
  failed: { label: 'Con error', icon: '✖', tone: 'error' },
  expired: { label: 'Vencido', icon: '⌛', tone: 'neutral' },
};

export function statusInfo(s: string): StatusInfo {
  return STATUS[s as ExecutionStatus] ?? { label: 'Estado desconocido', icon: '?', tone: 'neutral' };
}
