import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, ApiError } from '../../api/client';
import type { AdminVersionView } from '../../api/adminTypes';
import type { ExecutionStatus, RecipeInput } from '../../api/types';
import { Alert } from '../../components/Alert';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { JoinMetrics } from '../../components/JoinMetrics';
import { ResultPreview } from '../../components/ResultPreview';
import { UploadSection } from '../../components/UploadSection';
import { formatCount } from '../../lib/format';
import { clearDraft, getDraft, newKey } from '../../lib/drafts';
import { statusInfo } from '../../lib/status';
import { errorMessage } from '../../messages/catalog';
import { buildUploads } from '../executions/WizardPage';
import { useExecutionPolling } from '../executions/usePolling';
import { useUploads } from '../executions/useUploads';
import type { EditorApi } from './useEditor';
import { datasetLabel, stepName, STEP_TYPE_LABEL } from './model';

const testShas = new Map<string, string>();

export interface TestRun { id: string; sha: string }

const OK: ExecutionStatus[] = ['succeeded', 'succeeded_with_warnings'];
const TEST_TITLES: Record<string, string> = {
  succeeded: 'Prueba terminada', succeeded_with_warnings: 'Prueba terminada con observaciones', failed: 'La prueba falló',
  expired: 'La prueba venció', queued: 'Prueba en espera', running: 'Probando…',
};

function TestRunPanel({ id, stale, onStatus }: { id: string; stale: boolean; onStatus: (id: string, s: ExecutionStatus) => void }) {
  const { execution: ex, error, fatal } = useExecutionPolling(id);
  useEffect(() => { if (ex) onStatus(id, ex.status); }, [ex?.status, id]); // eslint-disable-line react-hooks/exhaustive-deps
  const [dl, setDl] = useState<string | null>(null);
  if (fatal) return <Alert tone="error" title="No pudimos leer la prueba" assertive>{error}</Alert>;
  if (!ex) return <p role="status">Cargando la prueba…</p>;
  const st = statusInfo(ex.status);
  const running = ex.status === 'queued' || ex.status === 'running';
  const s = ex.summary;
  const m: [string, number | null | undefined][] = [
    ['Filas procesadas', s?.processed], ['Emparejadas', s?.matched], ['Sin coincidencia', s?.unmatched], ['Duplicadas', s?.duplicates],
  ];
  return (
    <section className={stale ? 'stale' : undefined} aria-label="Resultado de la prueba" data-testid="test-result">
      {stale && <p role="status" data-testid="test-stale">⚠ Prueba de una versión anterior de tus cambios. Volvé a probar.</p>}
      <p data-testid="test-status" data-status={ex.status}><span aria-hidden="true">{st.icon}</span> <strong>{TEST_TITLES[ex.status] ?? st.label}</strong></p>
      {running && <p className="progress-line"><span className="spinner" aria-hidden="true" /> Estamos procesando la prueba. Podés salir y volver: sigue corriendo.</p>}
      {ex.status === 'succeeded_with_warnings' && <p>La prueba terminó con observaciones. Revisalas antes de publicar.</p>}
      {!running && ex.status !== 'failed' && ex.status !== 'expired' && (
        <>
          <dl className="metrics">
            {m.map(([k, v]) => <div key={k}><dt>{k}</dt><dd className={v == null ? 'na' : undefined}>{formatCount(v)}</dd></div>)}
          </dl>
          {s?.joins && <JoinMetrics joins={s.joins} testId="test-joins" />}
        </>
      )}
      {!running && ex.status !== 'expired' && ex.artifacts.length > 0 && (
        <>
          <ResultPreview key={ex.execution_id} executionId={ex.execution_id} artifacts={ex.artifacts} />
          <div className="actions">
            {ex.artifacts.map((a) => (
              <button key={a.artifact_id} type="button" className="btn small" aria-disabled={dl !== null || undefined}
                onClick={() => { if (dl) return; setDl(a.artifact_id); void api.downloadArtifact(ex.execution_id, a).catch(() => undefined).finally(() => setDl(null)); }}>
                {a.kind === 'issues' ? 'Descargar inconsistencias de la prueba' : 'Descargar reporte de la prueba'}
              </button>
            ))}
          </div>
        </>
      )}
      <p className="hint">La prueba comprueba que la receta se ejecuta. No comprueba que el resultado coincida con el reporte aprobado: eso lo valida el sector.</p>
    </section>
  );
}

function TestZone({ view, canRun, blockReason, onRun, running, goStep }: {
  goStep: (n: 2) => void; view: AdminVersionView; canRun: boolean; blockReason: string | null; running: boolean;
  onRun: (uploads: Record<string, string | string[]>, key: string) => Promise<string | null>;
}) {
  const inputs = view.inputs as RecipeInput[];
  const dkey = `test:${view.recipe_id}:${view.version}`;
  const sha = view.definition_sha256;
  // Si la receta cambió desde la última carga de prueba, esas cargas ya no sirven: se vacían con aviso.
  const [stale] = useState(() => {
    const prev = testShas.get(dkey);
    testShas.set(dkey, sha);
    if (prev && prev !== sha && Object.values(getDraft(dkey).uploads).some((l) => l.length)) { clearDraft(dkey); return true; }
    return false;
  });
  const draft = getDraft(dkey);
  const up = useUploads({ recipeId: view.recipe_id, version: view.version, mode: 'test', draft, inputs });
  const [err, setErr] = useState<string | null>(null);
  const missing = inputs.filter((i) => i.required && !(up.uploads[i.input_id]?.length)).map((i) => i.label);
  const bad = inputs.filter((i) => up.failed(i.input_id) || (up.uploads[i.input_id] ?? []).some((u) => u.validation.status === 'invalid')).map((i) => i.label);
  const reason = blockReason ?? (up.busy ? 'Esperá a que termine la revisión de los archivos.' : missing.length ? `Falta cargar: ${missing.join(', ')}.` : bad.length ? `Hay archivos para reemplazar: ${bad.join(', ')}.` : null);
  const disabled = !canRun || reason !== null || running;
  const clicking = useRef(false);
  async function run() {
    if (disabled || clicking.current) return;
    clicking.current = true;
    setErr(null);
    const key = (draft.idempotencyKey = newKey());
    const msg = await onRun(buildUploads(inputs, up.uploads), key);
    if (msg) {
      setErr(msg);
      if (msg.includes('volvé a cargar los archivos de prueba')) { for (const i of inputs) up.discard(i.input_id, null, ''); clearDraft(dkey); }
    }
    clicking.current = false;
  }
  return (
    <div data-testid="test-zone">
      <p className="hint">Prueba (no queda en el historial de los operadores). Usá archivos ficticios o aprobados para pruebas. No cargues datos reales sin autorización.</p>
      <div role="status" aria-live="polite" className="visually-hidden">{up.announce}</div>
      {stale && <Alert tone="warning" title="Cambiaste la receta: volvé a cargar los archivos de prueba." testId="test-reset" />}
      <UploadSection inputs={inputs} up={up} />
      {inputs.filter((i) => (up.uploads[i.input_id] ?? []).some((u) => u.validation.issues.some((x) => x.code === 'INVALID_VALUES' && x.params.reason === 'null_not_allowed'))).map((i) => (
        <div key={i.input_id} className="hint" data-testid={`null-hint-${i.input_id}`}>
          <p>En «{i.label}» hay celdas vacías en columnas que no las admiten. Si esa columna puede venir vacía, marcá «Puede estar vacía» en el paso Fuentes.</p>
          <button type="button" className="btn small" onClick={() => goStep(2)}>Ir a Fuentes<span className="visually-hidden"> para revisar «{i.label}»</span></button>
        </div>
      ))}
      {err && <Alert tone="error" title="No se pudo iniciar la prueba" assertive testId="test-error"><p>{err}</p></Alert>}
      <button type="button" className="btn" aria-disabled={disabled || undefined} aria-describedby="motivo-probar" onClick={() => void run()} data-testid="test-button">
        {running ? 'Probando…' : 'Probar receta'}
      </button>
      {reason && <p className="reason" id="motivo-probar" data-testid="test-reason">{reason}</p>}
    </div>
  );
}

export function PublishStep({ ed, testRun, setTestRun, goStep, onPublished }: {
  ed: EditorApi; testRun: TestRun | null; setTestRun: (t: TestRun) => void; goStep: (n: 1 | 2 | 3 | 4) => void; onPublished: (v: AdminVersionView) => void;
}) {
  const { def, view, dirty, errors } = ed;
  const [live, setLive] = useState<{ id: string; status: ExecutionStatus } | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [pubError, setPubError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const sha = view?.definition_sha256 ?? '';
  const lt = testRun
    ? { id: testRun.id, matches: testRun.sha === sha }
    : view?.last_test ? { id: view.last_test.execution_id, matches: view.last_test.matches_current_definition } : null;
  const status: ExecutionStatus | undefined = lt ? (live?.id === lt.id ? live.status : view?.last_test?.execution_id === lt.id ? view.last_test.status : undefined) : undefined;
  const valid = errors.length === 0;
  const testOk = !!lt && lt.matches && !!status && OK.includes(status);

  let reason: string | null = null;
  if (dirty) reason = 'Guardá el borrador para poder publicar.';
  else if (!valid) reason = `Corregí ${errors.length === 1 ? 'el error' : `los ${errors.length} errores`} de arriba para poder publicar.`;
  else if (!lt || !lt.matches || status === 'expired') reason = 'Falta una prueba exitosa con esta versión. Si cambiás algo tendrás que volver a probar.';
  else if (status === 'queued' || status === 'running' || !status) reason = 'La prueba todavía está en curso. Esperá a que termine.';
  else if (status === 'failed') reason = 'La última prueba falló. Corregí y volvé a probar.';
  const canPublish = reason === null;

  const testBlock = dirty ? 'Guardá el borrador para poder probar.' : !valid ? `Corregí ${errors.length === 1 ? 'el error' : `los ${errors.length} errores`} de arriba para poder probar.` : !view?.inputs ? 'La receta tiene que ser válida para poder probarla.' : null;

  async function runTest(uploads: Record<string, string | string[]>, key: string): Promise<string | null> {
    if (!view) return null;
    setStarting(true);
    try {
      const r = await api.createExecution({ recipe_id: view.recipe_id, recipe_version: view.version, uploads, idempotency_key: key, mode: 'test' });
      setTestRun({ id: r.execution_id, sha });
      return null;
    } catch (e) {
      if (e instanceof ApiError && e.code === 'RECIPE_VERSION_MISMATCH') return 'Cambiaste el borrador después de cargar los archivos: volvé a cargar los archivos de prueba.';
      return errorMessage(e);
    } finally { setStarting(false); }
  }

  async function publish() {
    if (!view || publishing) return;
    setPublishing(true); setPubError(null); setConfirm(false);
    try {
      onPublished(await api.admin.publish(view.recipe_id, view.version));
    } catch (e) {
      if (e instanceof ApiError && e.code === 'PUBLISH_REQUIREMENTS_NOT_MET') {
        const codes = e.details.map((d) => d.code);
        const motivo = codes.includes('DEFINITION_INVALID') ? 'la receta tiene errores' : codes.includes('TEST_REQUIRED') ? 'falta una prueba exitosa con la versión actual' : 'faltan requisitos';
        setPubError(errorMessage(e, { reason: motivo }));
      } else setPubError(errorMessage(e));
      setPublishing(false);
    }
  }

  return (
    <>
      <section aria-labelledby="sum-title" data-testid="publish-summary">
        <h3 id="sum-title">1. Resumen de la receta</h3>
        <ul>
          <li><strong>Nombre:</strong> {def.display_name} · Borrador v{view?.version ?? 1}</li>
          <li><strong>Fuentes:</strong> {def.inputs.map((i) => `${i.label}${i.multiple ? ` (varios archivos, hasta ${i.multiple.max_files})` : ''}`).join(' · ') || 'ninguna'}</li>
          <li><strong>Pasos:</strong> {def.steps.length ? <ol>{def.steps.map((s) => <li key={s.id}>{STEP_TYPE_LABEL[s.op]}: {stepName(s)}</li>)}</ol> : 'ninguno'}</li>
          <li><strong>Salida:</strong> {def.outputs.file_basename ? `${def.outputs.file_basename}.xlsx` : 'sin nombre'} (hojas: {def.outputs.sheets.map((s) => `${s.sheet_name || 'sin nombre'} ← ${datasetLabel(def, s.dataset)}`).join(', ') || 'ninguna'}) + Inconsistencias</li>
        </ul>
        <div className="actions">
          <button type="button" className="btn small" onClick={() => goStep(2)}>Editar fuentes</button>
          <button type="button" className="btn small" onClick={() => goStep(3)}>Editar combinaciones</button>
          <button type="button" className="btn small" onClick={() => goStep(4)}>Editar salidas</button>
        </div>
      </section>

      <section aria-labelledby="val-title">
        <h3 id="val-title">2. Estado de validación</h3>
        <p data-testid="validation-state" role="status">{valid ? '✔ La receta es válida.' : `✖ ${errors.length} ${errors.length === 1 ? 'error para corregir' : 'errores para corregir'}.`}</p>
        {!valid && <ul>{errors.slice(0, 10).map((e, i) => <li key={i}>{e.message_es}</li>)}</ul>}
        <p>Validación funcional con el sector: ⏳ Pendiente (la prueba técnica no la reemplaza).</p>
      </section>

      <section aria-labelledby="test-title">
        <h3 id="test-title">3. Probá la receta como la va a usar el operador</h3>
        {view?.inputs && !dirty
          ? <TestZone key={sha} view={view} canRun={!testBlock} blockReason={testBlock} onRun={runTest} running={starting} goStep={() => goStep(2)} />
          : <p className="reason" data-testid="test-blocked">{testBlock ?? 'Guardá el borrador para poder probar.'}</p>}
      </section>

      <section aria-labelledby="res-title">
        <h3 id="res-title">4. Resultado de la prueba</h3>
        {lt ? <TestRunPanel key={lt.id} id={lt.id} stale={!lt.matches} onStatus={(id, s) => setLive({ id, status: s })} /> : <p>Todavía no hiciste ninguna prueba de esta versión.</p>}
      </section>

      {pubError && <Alert tone="error" title="No se pudo publicar" assertive testId="publish-error"><p>{pubError}</p></Alert>}
      <div className="actions">
        <button type="button" className={`btn${testOk ? ' primary' : ''}`} aria-disabled={!canPublish || publishing || undefined} aria-describedby="motivo-publicar"
          onClick={() => { if (canPublish && !publishing) setConfirm(true); }} data-testid="publish-button">
          {publishing ? 'Publicando…' : 'Publicar'}
        </button>
      </div>
      <p className="reason" id="motivo-publicar" data-testid="publish-reason">{reason ?? 'La prueba de esta versión está lista. Podés publicar.'}</p>
      {confirm && (
        <ConfirmDialog title="Publicar versión"
          message={`¿Publicar la versión v${view?.version} de “${def.display_name}”? Los operadores van a empezar a usar esta versión. La versión publicada anterior, si la hay, pasará a “Retirada”. Una versión publicada no se puede editar: para cambiarla vas a crear una nueva versión. Recordá que la validación del sector sobre el resultado sigue pendiente.`}
          confirmLabel="Publicar versión" onConfirm={() => void publish()} onCancel={() => setConfirm(false)} />
      )}
      <p><Link to="/admin/recetas">Volver al listado</Link></p>
    </>
  );
}
