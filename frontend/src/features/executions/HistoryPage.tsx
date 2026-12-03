import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../api/client';
import type { ExecutionListItem } from '../../api/types';
import { Alert } from '../../components/Alert';
import { useFocusHeading } from '../../components/hooks';
import { useMe } from '../../components/MeContext';
import { StatusBadge } from '../../components/StatusBadge';
import { formatDateTime } from '../../lib/format';
import { errorMessage } from '../../messages/catalog';

const FILTERS: { value: string; label: string }[] = [
  { value: '', label: 'Todos' },
  { value: 'running', label: 'Procesando' },
  { value: 'queued', label: 'En espera' },
  { value: 'succeeded', label: 'Terminado' },
  { value: 'succeeded_with_warnings', label: 'Terminado con observaciones' },
  { value: 'failed', label: 'Con error' },
  { value: 'expired', label: 'Vencido' },
];

export function HistoryPage() {
  const me = useMe();
  const h1 = useFocusHeading<HTMLHeadingElement>('history');
  const [status, setStatus] = useState('');
  const [items, setItems] = useState<ExecutionListItem[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [rowError, setRowError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    setLoading(true);
    setError(null);
    api.listExecutions({ status }, ctrl.signal)
      .then((r) => { setItems(r.items); setCursor(r.next_cursor); setLoading(false); })
      .catch((e: unknown) => {
        if (e instanceof DOMException && e.name === 'AbortError') return;
        setError(errorMessage(e));
        setLoading(false);
      });
    return () => ctrl.abort();
  }, [status, tick]);

  async function more() {
    try {
      const r = await api.listExecutions({ status, cursor });
      setItems((cur) => [...cur, ...r.items]);
      setCursor(r.next_cursor);
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  async function downloadReport(id: string) {
    setRowError(null);
    try {
      const ex = await api.getExecution(id);
      const a = ex.artifacts.find((x) => x.kind === 'report') ?? ex.artifacts[0];
      if (!a) { setRowError(errorMessage({ code: 'ARTIFACT_NOT_FOUND' })); return; }
      await api.downloadArtifact(id, a);
    } catch (e) {
      setRowError(errorMessage(e));
    }
  }

  return (
    <>
      <h1 ref={h1} tabIndex={-1}>Historial</h1>
      <div className="toolbar">
        <div className="field">
          <label htmlFor="filtro-estado">Estado</label>
          <select id="filtro-estado" value={status} onChange={(e) => setStatus(e.target.value)}>
            {FILTERS.map((f) => <option key={f.value} value={f.value}>{f.label}</option>)}
          </select>
        </div>
      </div>

      <div role="status" aria-live="polite">{loading && <p data-testid="history-loading">Cargando historial…</p>}</div>
      {error && (
        <Alert tone="error" title="No pudimos cargar el historial" assertive>
          <p>{error}</p>
          <button type="button" className="btn small" onClick={() => setTick((t) => t + 1)}>Reintentar</button>
        </Alert>
      )}
      {rowError && <Alert tone="error" title="No se pudo descargar" assertive><p>{rowError}</p></Alert>}

      {!loading && !error && items.length === 0 && (
        <div data-testid="history-empty">
          {status ? (
            <p>No hay ejecuciones con ese estado. Probá con otro filtro.</p>
          ) : (
            <>
              <p>Todavía no hiciste ninguna ejecución. Elegí un proceso para empezar.</p>
              <Link className="btn primary" to="/">Ir a Procesos</Link>
            </>
          )}
        </div>
      )}

      {items.length > 0 && (
        <table className="history" data-testid="history-table">
          <caption className="visually-hidden">Ejecuciones anteriores</caption>
          <thead>
            <tr>
              <th scope="col">Fecha y hora</th>
              <th scope="col">Proceso</th>
              <th scope="col">Estado</th>
              <th scope="col">Usuario</th>
              <th scope="col">Acciones</th>
            </tr>
          </thead>
          <tbody>
            {items.map((it) => {
              const active = it.status === 'queued' || it.status === 'running';
              return (
                <tr key={it.execution_id} data-testid={`history-row-${it.execution_id}`}>
                  <td data-label="Fecha y hora">{formatDateTime(it.created_at)}</td>
                  <td data-label="Proceso">{it.display_name}</td>
                  <td data-label="Estado"><StatusBadge status={it.status} /></td>
                  <td data-label="Usuario">{me && me.user_id === it.requested_by.user_id ? 'Vos' : it.requested_by.display_name}</td>
                  <td data-label="Acciones">
                    <div className="row-actions">
                      <Link className="btn small" to={`/ejecuciones/${it.execution_id}`}>
                        {active ? 'Ver estado' : it.status === 'expired' ? 'Ver detalle' : 'Ver resultado'}
                        <span className="visually-hidden"> de {it.display_name} del {formatDateTime(it.created_at)}</span>
                      </Link>
                      {it.can_download && (
                        <button type="button" className="btn small" onClick={() => void downloadReport(it.execution_id)}>
                          Descargar reporte<span className="visually-hidden"> de {it.display_name} del {formatDateTime(it.created_at)}</span>
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      {cursor && <div className="actions"><button type="button" className="btn" onClick={() => void more()}>Mostrar más</button></div>}
    </>
  );
}
