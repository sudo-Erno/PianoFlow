import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import { api, ApiError } from '../../api/client';
import type { AdminVersionView } from '../../api/adminTypes';
import { Alert } from '../../components/Alert';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { Dialog } from '../../components/Dialog';
import { useFocusHeading } from '../../components/hooks';
import { useLoad } from '../../lib/useLoad';
import { errorMessage } from '../../messages/catalog';
import { AdvancedJson } from './AdvancedJson';
import { CombineStep } from './CombineStep';
import { EditorCtx, type EditorCtxValue } from './fields';
import { GeneralStep } from './GeneralStep';
import { OutputsStep } from './OutputsStep';
import { PublishStep, type TestRun } from './PublishStep';
import { SourcesStep } from './SourcesStep';
import { emptyDefinition, stepOfPath } from './model';
import { useEditor } from './useEditor';
import { WorkbookSamplesCtx, mergeWorkbookSampleErrors, workbookSampleErrors, type WorkbookSamples } from './WorkbookSamples';

const STEP_NAMES = ['Datos generales', 'Fuentes', 'Combinaciones', 'Salidas', 'Revisar, probar y publicar'] as const;
const STEP_HELP = [
  'Contanos cómo se llama el proceso y cómo se redondean los importes.',
  'Cargá Excel de muestra, elegí sus hojas y la fila de títulos y seleccioná las columnas.',
  '¿Qué querés hacer con los archivos?',
  '¿Qué archivos va a descargar el operador?',
  'Revisá, probá con archivos de prueba y publicá.',
];

export function EditorPage() {
  const { recipeId, version } = useParams();
  const location = useLocation();
  const pre = (location.state as { view?: AdminVersionView } | null)?.view;
  const isNew = !recipeId;
  const load = useLoad(
    (s) => (isNew ? Promise.resolve(null) : pre && pre.recipe_id === recipeId ? Promise.resolve(pre) : api.admin.getVersion(recipeId as string, Number(version), s)),
    [recipeId, version],
  );
  if (load.loading) return <p role="status">Cargando receta…</p>;
  if (load.error) {
    return (
      <>
        <Alert tone="error" title="No pudimos abrir la receta" assertive><p>{load.error}</p></Alert>
        <div className="actions"><button type="button" className="btn" onClick={load.reload}>Reintentar</button><Link className="btn" to="/admin/recetas">Volver al listado</Link></div>
      </>
    );
  }
  const view = load.data;
  const st = (location.state as { step?: number } | null)?.step;
  return <Editor key={view ? `${view.recipe_id}-${view.version}` : 'nueva'} initial={view} initialStep={st === 5 && view?.status === 'draft' ? 5 : 1} />;
}

function Editor({ initial, initialStep = 1 }: { initial: AdminVersionView | null; initialStep?: 1 | 5 }) {
  const ed = useEditor({ view: initial, def: initial ? initial.definition : emptyDefinition('', '', '') });
  const { def, view } = ed;
  const [samples, setSamples] = useState<WorkbookSamples>({});
  const sampleErrors = useMemo(() => workbookSampleErrors(def, samples), [def, samples]);
  const errors = useMemo(() => mergeWorkbookSampleErrors(def, ed.errors, sampleErrors), [def, ed.errors, sampleErrors]);
  const readOnly = !!view && view.status !== 'draft';
  const [step, setStep] = useState<1 | 2 | 3 | 4 | 5>(initialStep);
  const [attempted, setAttempted] = useState<Set<number>>(new Set());
  const [touched, setTouched] = useState<Set<string>>(new Set());
  const [visited, setVisited] = useState<Set<number>>(new Set([1]));
  const [advanced, setAdvanced] = useState(false);
  const [announce, setAnnounce] = useState('');
  const [testRun, setTestRun] = useState<TestRun | null>(null);
  const [published, setPublished] = useState<AdminVersionView | null>(null);
  const [leave, setLeave] = useState(false);
  const [creating, setCreating] = useState(false);
  const [focusRequest, setFocusRequest] = useState<{ path: string }>();
  const navigate = useNavigate();
  const h2 = useFocusHeading<HTMLHeadingElement>(`${step}-${advanced}`);

  useEffect(() => {
    if (!ed.dirty) return;
    const h = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ''; };
    window.addEventListener('beforeunload', h);
    return () => window.removeEventListener('beforeunload', h);
  }, [ed.dirty]);

  const isAttempted = (n: number) => attempted.has(n);
  const ctx: EditorCtxValue = useMemo(() => ({
    def, change: ed.change, errors, readOnly, focusRequest,
    visible: (path) => {
      if (attempted.has(stepOfPath(path))) return true;
      for (const t of touched) if (path === t || path.startsWith(`${t}.`) || t.startsWith(`${path}.`)) return true;
      return false;
    },
    touch: (path) => setTouched((t) => (t.has(path) ? t : new Set(t).add(path))),
    announce: setAnnounce,
  }), [def, ed.change, errors, readOnly, attempted, touched, focusRequest]);

  const stepErrors = (n: number) => n <= 4 ? errors.filter((e) => stepOfPath(e.path) === n) : [];
  const stepIcon = (n: number) => {
    if (n === 5 || !visited.has(n)) return { icon: '', text: '' };
    const c = stepErrors(n).length;
    return c ? { icon: '✖', text: 'con errores' } : { icon: '✔', text: 'completo' };
  };

  async function goStep(n: 1 | 2 | 3 | 4 | 5): Promise<boolean> {
    if (n === step && !advanced) return true;
    if (!readOnly && n > 2 && sampleErrors.length) {
      setStep(2);
      setAdvanced(false);
      setAttempted((a) => new Set(a).add(2));
      setAnnounce('Completá la selección de columnas de los Excel de muestra antes de continuar.');
      return false;
    }
    if (!readOnly && ed.dirty) {
      // La receta nueva se crea recién cuando datos generales está completo.
      if (!view && stepErrors(1).some((e) => e.path === 'recipe_id' || e.path === 'display_name' || e.path === 'description')) {
        setAttempted((a) => new Set(a).add(1));
        return false;
      }
      const ok = await ed.save();
      if (!ok) return false;
    }
    setAdvanced(false);
    setStep(n);
    setVisited((v) => new Set(v).add(n));
    return true;
  }

  const blockers = stepErrors(step);
  const nextBlocked = step <= 4 && blockers.length > 0;
  const onlyPending = blockers.length > 0 && blockers.every((e) => e.code === 'SAMPLE_PENDING');

  useEffect(() => {
    if (!focusRequest) return;
    let highlighted: HTMLElement | undefined;
    let clearHighlight: ReturnType<typeof setTimeout> | undefined;
    // Los paneles de la fuente y la columna se abren antes de buscar el control en el DOM.
    const timer = setTimeout(() => {
      let path = focusRequest.path;
      while (path) {
        const el = Array.from(document.querySelectorAll<HTMLElement>('[data-path]')).find((node) => node.dataset.path === path);
        if (el) {
          const selector = 'input:not([disabled]):not([type="file"]),select:not([disabled]),textarea:not([disabled]),button:not([disabled])';
          const control = el.matches(selector) ? el : el.querySelector<HTMLElement>(selector) ?? el;
          if (!control.matches('input,select,textarea,button') && !control.hasAttribute('tabindex')) control.tabIndex = -1;
          control.focus({ preventScroll: true });
          highlighted = control.closest<HTMLElement>('.sample-confirmation, .field') ?? el;
          highlighted.classList.add('field-attention');
          control.scrollIntoView?.({ behavior: 'smooth', block: 'center' });
          clearHighlight = setTimeout(() => highlighted?.classList.remove('field-attention'), 4000);
          return;
        }
        const dot = path.lastIndexOf('.');
        path = dot > 0 ? path.slice(0, dot) : '';
      }
    }, 0);
    return () => { clearTimeout(timer); clearTimeout(clearHighlight); highlighted?.classList.remove('field-attention'); };
  }, [focusRequest]);

  async function next() {
    if (nextBlocked) {
      setAttempted((a) => new Set(a).add(step));
      setAnnounce(onlyPending ? `Hay ${blockers.length} ${blockers.length === 1 ? 'acción pendiente' : 'acciones pendientes'} antes de continuar.`
        : `Hay ${blockers.length} ${blockers.length === 1 ? 'error' : 'errores'} para corregir en este paso.`);
      document.getElementById('resumen-errores')?.focus();
      return;
    }
    if (step < 5) await goStep((step + 1) as 2 | 3 | 4 | 5);
  }

  function gotoField(path: string) {
    setFocusRequest({ path });
  }

  async function newVersionFrom() {
    if (!view) return;
    setCreating(true);
    try {
      const v = await api.admin.newVersion(view.recipe_id, view.version);
      navigate(`/admin/recetas/${encodeURIComponent(v.recipe_id)}/versiones/${v.version}/editar`, { state: { view: v } });
    } catch (e) {
      setAnnounce(errorMessage(e, { name: def.display_name }));
      setCreating(false);
    }
  }

  const saveText = ed.saveState.status === 'saving' ? 'Guardando…'
    : ed.dirty ? '● Cambios sin guardar'
    : ed.saveState.status === 'saved' ? `✔ Guardado a las ${ed.saveState.at}${ed.serverErrors.length ? `. Todavía tiene ${ed.serverErrors.length} errores` : ''}` : view ? '✔ Sin cambios pendientes' : 'Todavía no guardaste esta receta';

  if (published) {
    return (
      <Alert tone="success" title={`✔ Versión v${published.version} publicada. Los operadores ya pueden usarla.`} testId="published">
        <div className="actions"><Link className="btn primary" to="/admin/recetas">Ir al listado</Link></div>
      </Alert>
    );
  }

  const conflict = ed.conflict;
  return (
    <WorkbookSamplesCtx.Provider value={{ samples, setSamples }}>
    <EditorCtx.Provider value={ctx}>
      <p className="step-label">{view ? `Borrador v${view.version}` : 'Nueva receta'}{readOnly ? ` · ${view?.status === 'published' ? 'Publicada' : view?.status === 'discarded' ? 'Descartado' : 'Retirada'}` : ''}</p>
      <div className="editor-bar">
        <h1>{def.display_name || 'Nueva receta'}</h1>
        <p role="status" aria-live="polite" data-testid="save-status" className={ed.dirty ? 'dirty' : undefined}>{saveText}{ed.checking ? ' · Revisando…' : ''}</p>
        {!readOnly && (
          <button type="button" className="btn" aria-disabled={ed.saveState.status === 'saving' || !ed.dirty || undefined} onClick={() => { if (ed.dirty) void ed.save(); }} data-testid="save-button">
            Guardar borrador
          </button>
        )}
        <button type="button" className="link-btn" onClick={() => setAdvanced((a) => !a)} aria-pressed={advanced} data-testid="advanced-toggle">Vista avanzada (JSON)</button>
      </div>
      {readOnly && (
        <Alert tone="info" title={`Esta versión ya está ${view?.status === 'published' ? 'publicada' : view?.status === 'discarded' ? 'descartada' : 'retirada'} y no se puede modificar.`}>
          <p>Creá una nueva versión para hacer cambios; no afecta a los operadores hasta que la publiques.</p>
          <button type="button" className="btn small" aria-disabled={creating || undefined} onClick={() => void newVersionFrom()}>Crear nueva versión</button>
        </Alert>
      )}
      {ed.saveState.status === 'error' && (
        <Alert tone="error" title="No se pudo guardar" assertive testId="save-error">
          <p>{ed.saveState.message} Lo que escribiste sigue en pantalla.</p>
          <button type="button" className="btn small" onClick={() => void ed.save()}>Reintentar guardado</button>
        </Alert>
      )}
      <div role="status" aria-live="polite" className="visually-hidden" data-testid="editor-live">{announce}</div>

      <nav aria-label="Pasos del asistente">
        <ol className="stepper" data-testid="wizard-steps">
          {STEP_NAMES.map((name, i) => {
            const n = (i + 1) as 1 | 2 | 3 | 4 | 5;
            const st = stepIcon(n);
            return (
              <li key={name} aria-current={n === step && !advanced ? 'step' : undefined} className={st.icon === '✔' ? 'done' : undefined}>
                <button type="button" className="step-btn" onClick={() => void goStep(n)} data-testid={`go-step-${n}`}>
                  <span aria-hidden="true">{st.icon} {n}. </span>
                  <span className="visually-hidden">Paso {n}, </span>{name}{st.text && <span className="visually-hidden">: {st.text}</span>}
                </button>
              </li>
            );
          })}
        </ol>
      </nav>

      {advanced ? (
        <AdvancedJson def={def} readOnly={readOnly} onApply={(d) => { ed.setDef(d); setAdvanced(false); setAnnounce('Se aplicaron los cambios del JSON.'); }} onClose={() => setAdvanced(false)} />
      ) : (
        <>
          <h2 ref={h2} tabIndex={-1} data-testid="step-title">Paso {step} de 5 · {STEP_NAMES[step - 1]}</h2>
          <p>{STEP_HELP[step - 1]}</p>
          {isAttempted(step) && blockers.length > 0 && (
            <div role="alert" id="resumen-errores" tabIndex={-1} className={`alert ${onlyPending ? 'tone-warning' : 'tone-error'}`} data-testid="error-summary-step">
              <span aria-hidden="true">{onlyPending ? 'ℹ' : '✖'}</span>
              <div>
                <p className="alert-title">{onlyPending
                  ? `Hay ${blockers.length} ${blockers.length === 1 ? 'acción pendiente' : 'acciones pendientes'} antes de continuar:`
                  : `Hay ${blockers.length} ${blockers.length === 1 ? 'cosa' : 'cosas'} para corregir en este paso:`}</p>
                <ul>{blockers.map((e, i) => <li key={i}>{e.message_es} <button type="button" className="link-btn" onClick={() => gotoField(e.path)}>Ir al campo</button></li>)}</ul>
              </div>
            </div>
          )}
          {step === 1 && <GeneralStep created={!!view} idError={ed.idTaken} />}
          {step === 2 && <SourcesStep />}
          {step === 3 && <CombineStep />}
          {step === 4 && <OutputsStep />}
          {step === 5 && <PublishStep ed={ed} testRun={testRun} setTestRun={setTestRun} goStep={(n) => void goStep(n)} onPublished={setPublished} />}

          <div className="actions">
            <button type="button" className="btn" onClick={() => (step === 1 ? (ed.dirty ? setLeave(true) : navigate('/admin/recetas')) : void goStep((step - 1) as 1 | 2 | 3 | 4))}>
              {step === 1 ? 'Salir' : 'Atrás'}
            </button>
            <span className="spacer" />
            {step < 5 && (
              <button type="button" className="btn primary" aria-disabled={nextBlocked || undefined} aria-describedby={nextBlocked ? 'motivo-siguiente' : undefined} onClick={() => void next()} data-testid="next-button">
                Siguiente
              </button>
            )}
          </div>
          {nextBlocked && <p className="reason" id="motivo-siguiente" data-testid="next-reason">{blockers[0]?.message_es}</p>}
        </>
      )}

      {leave && (
        <ConfirmDialog title="Salir sin guardar" message="Tenés cambios sin guardar. Si salís, se pierden." confirmLabel="Salir sin guardar" onConfirm={() => { setLeave(false); navigate('/admin/recetas'); }} onCancel={() => setLeave(false)} />
      )}
      {conflict && <ConflictDialog ed={ed} />}
    </EditorCtx.Provider>
    </WorkbookSamplesCtx.Provider>
  );
}

function ConflictDialog({ ed }: { ed: ReturnType<typeof useEditor> }) {
  const c = ed.conflict;
  const downloaded = useRef(false);
  if (!c) return null;
  function download() {
    const blob = new Blob([JSON.stringify(ed.def, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = `copia_${ed.def.recipe_id || 'receta'}.json`;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
    downloaded.current = true;
  }
  return (
    <Dialog title="Alguien más modificó este borrador" onClose={() => ed.setConflict(null)} wide>
      <p data-testid="conflict-text">{errorMessage(new ApiError('EDIT_CONFLICT', 409), { author: c.author, time: c.time })}</p>
      {c.diff && (
        <div data-testid="conflict-diff">
          <p><strong>Qué cambió:</strong></p>
          {c.diff.length ? <ul>{c.diff.map((d, i) => <li key={i}>{d}</li>)}</ul> : <p>No encontramos diferencias visibles en los pasos.</p>}
        </div>
      )}
      <div className="actions">
        {!c.remote
          ? <button type="button" className="btn primary" onClick={() => void ed.peekRemote()} aria-disabled={c.loading || undefined} data-testid="conflict-view">Ver los cambios de la otra persona</button>
          : <button type="button" className="btn primary" onClick={() => ed.adoptRemote(c.remote as AdminVersionView)} data-testid="conflict-adopt">Cargar su versión (descarta mis cambios)</button>}
        <button type="button" className="btn" onClick={download} data-testid="conflict-download">Descargar mis cambios como copia</button>
        <button type="button" className="btn" onClick={() => ed.setConflict(null)} data-testid="conflict-keep">Seguir editando sin guardar</button>
      </div>
    </Dialog>
  );
}
