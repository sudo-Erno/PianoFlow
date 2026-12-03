import { useEffect } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Alert } from '../../components/Alert';
import { useFocusHeading } from '../../components/hooks';
import { Stepper } from '../../components/Stepper';
import { clearDraft, resetIdempotencyKey } from '../../lib/drafts';
import { formatDateTime } from '../../lib/format';
import { ResultView } from './ResultView';
import { useExecutionPolling } from './usePolling';

export function ExecutionPage() {
  const { executionId = '' } = useParams();
  const { execution: ex, error, fatal, connectionIssue } = useExecutionPolling(executionId);
  const terminal = ex && ex.status !== 'queued' && ex.status !== 'running';
  const processingHeading = useFocusHeading<HTMLHeadingElement>(ex ? 'p' : 'l');
  const resultHeading = useFocusHeading<HTMLHeadingElement>(terminal ? ex?.status : 'wait');

  useEffect(() => {
    if (!ex) return;
    if (ex.status === 'succeeded' || ex.status === 'succeeded_with_warnings') clearDraft(ex.recipe.recipe_id);
    else if (ex.status === 'failed') resetIdempotencyKey(ex.recipe.recipe_id);
  }, [ex?.status, ex?.recipe.recipe_id]); // eslint-disable-line react-hooks/exhaustive-deps

  if (fatal) {
    return (
      <>
        <Alert tone="error" title="No pudimos mostrar la ejecución" assertive testId="execution-error"><p>{error}</p></Alert>
        <div className="actions"><Link className="btn primary" to="/historial">Ver historial</Link></div>
      </>
    );
  }
  if (!ex) {
    return (
      <>
        <Stepper current={4} />
        <h1 ref={processingHeading} tabIndex={-1}>Cargando ejecución…</h1>
        <p role="status"><span className="spinner" aria-hidden="true" /> Buscando el estado de la ejecución…</p>
        {connectionIssue && <Alert tone="warning" title="Sin conexión por el momento"><p>{error}</p></Alert>}
      </>
    );
  }

  return (
    <>
      <Stepper current={4} />
      {connectionIssue && (
        <Alert tone="warning" title="Sin conexión por el momento" testId="connection-issue">
          <p>{error} La ejecución sigue su curso; seguimos intentando.</p>
        </Alert>
      )}
      {terminal ? (
        <ResultView execution={ex} headingRef={resultHeading} />
      ) : (
        <section aria-label="Procesamiento" data-testid="processing-view">
          <h1 ref={processingHeading} tabIndex={-1}>{ex.recipe.display_name} — Ejecución del {formatDateTime(ex.created_at)}</h1>
          <div role="status" aria-live="polite" data-testid="processing-status">
            <p className="progress-line">
              <span className="spinner" aria-hidden="true" />
              <strong>Estado: {ex.status === 'queued' ? 'En espera de turno' : 'Procesando archivos…'}</strong>
            </p>
            <ul style={{ listStyle: 'none', padding: 0 }}>
              <li>✔ Archivos recibidos</li>
              <li>{ex.status === 'queued' ? '○ Procesando archivos' : '● Procesando archivos…'}</li>
              <li>○ Preparando descargas</li>
            </ul>
          </div>
          <p>Esto puede tardar unos minutos. Podés salir de esta pantalla: la ejecución sigue y la vas a encontrar en el Historial.</p>
          <div className="actions"><Link className="btn" to="/historial">Volver al historial</Link></div>
        </section>
      )}
    </>
  );
}
