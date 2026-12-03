import { useEffect, useState } from 'react';
import { api, ApiError } from '../../api/client';
import { TERMINAL_STATUSES, type Execution } from '../../api/types';
import { errorMessage } from '../../messages/catalog';

/** Configurable para pruebas. Backoff suave: el estado real manda, no hay porcentajes. */
export const pollConfig = { initialMs: 1500, maxMs: 5000, factor: 1.4 };

export interface PollState { execution: Execution | null; error: string | null; fatal: boolean; connectionIssue: boolean }

export function useExecutionPolling(executionId: string): PollState {
  const [state, setState] = useState<PollState>({ execution: null, error: null, fatal: false, connectionIssue: false });

  useEffect(() => {
    const ctrl = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let delay = pollConfig.initialMs;
    let last: string | null = null;

    const tick = async () => {
      try {
        const ex = await api.getExecution(executionId, ctrl.signal);
        if (ctrl.signal.aborted) return;
        setState({ execution: ex, error: null, fatal: false, connectionIssue: false });
        if ((TERMINAL_STATUSES as readonly string[]).includes(ex.status)) return;
        if (ex.status !== last) { delay = pollConfig.initialMs; last = ex.status; }
        else delay = Math.min(pollConfig.maxMs, Math.round(delay * pollConfig.factor));
      } catch (e) {
        if (ctrl.signal.aborted || (e instanceof DOMException && e.name === 'AbortError')) return;
        const transient = e instanceof ApiError && (e.code === 'NETWORK_ERROR' || e.status >= 500);
        if (!transient) {
          setState((s) => ({ ...s, error: errorMessage(e), fatal: true }));
          return;
        }
        setState((s) => ({ ...s, error: errorMessage(e), connectionIssue: true }));
        delay = Math.min(pollConfig.maxMs, Math.round(delay * pollConfig.factor));
      }
      timer = setTimeout(tick, delay);
    };
    void tick();
    return () => { ctrl.abort(); if (timer) clearTimeout(timer); };
  }, [executionId]);

  return state;
}
