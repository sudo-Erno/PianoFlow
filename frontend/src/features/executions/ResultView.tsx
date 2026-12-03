import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../../api/client';
import type { Artifact, Execution, Issue } from '../../api/types';
import { Alert, type Tone } from '../../components/Alert';
import { IssueList } from '../../components/IssueList';
import { JoinMetrics } from '../../components/JoinMetrics';
import { clearDraft, resetIdempotencyKey } from '../../lib/drafts';
import { formatCount, formatDateTime, formatPeriod } from '../../lib/format';
import { statusInfo } from '../../lib/status';
import { errorMessage, getMessage } from '../../messages/catalog';

const METRICS: { key: 'processed' | 'matched' | 'unmatched' | 'duplicates' | 'excluded'; label: string }[] = [
  { key: 'processed', label: 'Filas procesadas' },
  { key: 'matched', label: 'Emparejadas' },
  { key: 'unmatched', label: 'Sin coincidencia' },
  { key: 'duplicates', label: 'Duplicadas' },
  { key: 'excluded', label: 'Excluidas' },
];

const TITLES: Record<string, string> = {
  succeeded: 'Terminado — reporte completo, sin observaciones',
  succeeded_with_warnings: 'Terminado con observaciones — revisá las inconsistencias antes de usar el reporte',
  failed: 'No se pudo completar el procesamiento',
  expired: 'Esta ejecución venció',
};

export function groupInputs(inputs: Execution['inputs']) {
  const groups: { input_id: string; label: string; items: Execution['inputs'] }[] = [];
  for (const i of [...inputs].sort((a, b) => (a.position ?? 1) - (b.position ?? 1))) {
    const g = groups.find((x) => x.input_id === i.input_id);
    if (g) g.items.push(i);
    else groups.push({ input_id: i.input_id, label: i.label, items: [i] });
  }
  return groups;
}

export function ResultView({ execution: ex, headingRef }: { execution: Execution; headingRef: React.RefObject<HTMLHeadingElement> }) {
  const navigate = useNavigate();
  const [dlError, setDlError] = useState<string | null>(null);
  const [downloading, setDownloading] = useState<string | null>(null);
  const st = statusInfo(ex.status);
  const report = ex.artifacts.find((a) => a.kind === 'report');
  const issuesFile = ex.artifacts.find((a) => a.kind === 'issues');
  const warn = ex.status === 'succeeded_with_warnings';
  const failed = ex.status === 'failed';
  const expired = ex.status === 'expired';
  const ok = ex.status === 'succeeded';
  const inputName = (id: string | null) => ex.inputs.find((i) => i.input_id === id);
  const ctxFor = (i: Issue) => {
    const inp = inputName(i.input_id);
    return { file: inp?.original_filename, source: inp?.label };
  };
  const failIssue = ex.issues.find((i) => i.code === 'JOB_FAILED');
  const otherIssues = ex.issues.filter((i) => i.code !== 'JOB_FAILED' && i.code !== 'EXECUTION_EXPIRED');
  const blocking = otherIssues.filter((i) => i.severity === 'blocking');
  const warnings = otherIssues.filter((i) => i.severity === 'warning');
  const infos = otherIssues.filter((i) => i.severity === 'info');

  async function download(a: Artifact) {
    if (downloading) return;
    setDownloading(a.artifact_id);
    setDlError(null);
    try {
      await api.downloadArtifact(ex.execution_id, a);
    } catch (e) {
      setDlError(errorMessage(e, { artifact: a.kind === 'issues' ? 'Inconsistencias' : 'Reporte final' }));
    } finally {
      setDownloading(null);
    }
  }

  const tone: Tone = ok ? 'success' : warn ? 'warning' : failed ? 'error' : 'neutral';
  const recipePath = `/procesos/${encodeURIComponent(ex.recipe.recipe_id)}`;

  function rerun() {
    clearDraft(ex.recipe.recipe_id);
    navigate(recipePath);
  }
  function retry() {
    resetIdempotencyKey(ex.recipe.recipe_id);
    navigate(recipePath, { state: { step: 3 } });
  }

  function dlButton(a: Artifact | undefined, label: string, primary: boolean, id: string) {
    if (!a) {
      return <p className="reason" data-testid={`${id}-unavailable`}>{expired ? 'Ya no está disponible.' : 'No disponible en esta ejecución.'}</p>;
    }
    return (
      <button type="button" className={`btn${primary ? ' primary' : ''}`} aria-disabled={downloading !== null} onClick={() => void download(a)} data-testid={id}>
        {downloading === a.artifact_id ? 'Descargando…' : label}
      </button>
    );
  }

  return (
    <section aria-label="Resultado de la ejecución">
      <Alert tone={tone} testId="result-card">
        <h1 ref={headingRef} tabIndex={-1} data-testid="result-title" data-status={ex.status}>
          <span aria-hidden="true">{st.icon}</span> {TITLES[ex.status] ?? st.label}
        </h1>
        {ok && <p>Todas las validaciones se aprobaron. Sin registros para revisar.</p>}
        {warn && (
          <p data-testid="warn-note">
            El reporte se generó, pero hay registros o controles que requieren revisión. Un registro sin coincidencia no significa que esté bien: hay que revisarlo.
          </p>
        )}
        {failed && <p>{getMessage('JOB_FAILED', failIssue?.params ?? {})}</p>}
        {expired && <p>{getMessage('EXECUTION_EXPIRED', { date: ex.expires_at ? formatDateTime(ex.expires_at) : undefined })}</p>}
        <p>
          {ex.recipe.display_name} · Ejecutado el {formatDateTime(ex.finished_at ?? ex.created_at)} por {ex.requested_by.display_name} · Período: {formatPeriod(ex.period)}
        </p>
      </Alert>

      {!failed && (
        <>
          <h2>Resumen</h2>
          <dl className="metrics" data-testid="metrics">
            {METRICS.map((m) => {
              const v = ex.summary ? ex.summary[m.key] : null;
              const na = v === null || v === undefined;
              return (
                <div key={m.key}>
                  <dt>{m.label}</dt>
                  <dd className={na ? 'na' : undefined} data-testid={`metric-${m.key}`}>{formatCount(v)}</dd>
                </div>
              );
            })}
          </dl>
        </>
      )}

      {!failed && ex.summary?.joins && <JoinMetrics joins={ex.summary.joins} />}

      {ex.inputs.length > 0 && (
        <>
          <h2>Archivos usados</h2>
          <ul data-testid="used-files">
            {groupInputs(ex.inputs).map((g) => (
              <li key={g.input_id}>
                {g.items.length > 1 ? (
                  <>
                    {g.label}: {g.items.length} archivos, {formatCount(g.items.every((i) => i.row_count != null) ? g.items.reduce((a, i) => a + (i.row_count ?? 0), 0) : null)}
                    <ol>{g.items.map((i) => <li key={i.upload_id}>{i.original_filename} · {formatCount(i.row_count)}</li>)}</ol>
                  </>
                ) : (
                  <>{g.label}: {g.items[0]?.original_filename} · {formatCount(g.items[0]?.row_count)}</>
                )}
              </li>
            ))}
          </ul>
        </>
      )}

      {(blocking.length > 0 || warnings.length > 0 || infos.length > 0) && (
        <>
          <h2>{blocking.length > 0 ? 'Errores y advertencias' : 'Advertencias'}</h2>
          <IssueList issues={[...blocking, ...warnings, ...infos]} ctx={ctxFor} testId="result-issues" />
        </>
      )}

      {dlError && <Alert tone="error" title="No se pudo descargar" assertive testId="download-error"><p>{dlError}</p></Alert>}

      {!expired && (
        <>
          <h2>Descargas</h2>
          <div className="downloads">
            {!failed && (
              <div className="card">
                <h3>Reporte final</h3>
                <p>Excel con el resultado del proceso.</p>
                {dlButton(report, 'Descargar reporte final', !warn, 'download-report')}
              </div>
            )}
            <div className="card">
              <h3>Inconsistencias</h3>
              <p>Excel con cada registro a revisar: archivo, hoja, fila y motivo.</p>
              {dlButton(issuesFile, 'Descargar inconsistencias', warn || failed, 'download-issues')}
            </div>
          </div>
        </>
      )}

      <div className="actions">
        {failed && <button type="button" className="btn primary" onClick={retry} data-testid="retry-button">Reintentar</button>}
        {failed && <button type="button" className="btn" onClick={rerun} data-testid="reload-files-button">Volver a cargar archivos</button>}
        {!failed && <button type="button" className={`btn${expired ? ' primary' : ''}`} onClick={rerun} data-testid="rerun-button">Ejecutar nuevamente</button>}
        <Link className="btn" to="/historial">Ver historial</Link>
      </div>
    </section>
  );
}
