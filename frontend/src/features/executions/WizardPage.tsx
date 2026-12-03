import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import { api, ApiError } from '../../api/client';
import type { RecipeDetail, RecipeInput, Upload } from '../../api/types';
import { Alert } from '../../components/Alert';
import { useFocusHeading } from '../../components/hooks';
import { Stepper } from '../../components/Stepper';
import { UploadSection } from '../../components/UploadSection';
import { useUploads } from './useUploads';
import { getDraft, newKey } from '../../lib/drafts';
import { useLoad } from '../../lib/useLoad';
import { errorMessage } from '../../messages/catalog';
import { ReviewStep, summarize } from './ReviewStep';


export function WizardPage() {
  const { recipeId = '' } = useParams();
  const { data: recipe, error, loading, reload } = useLoad((s) => api.getRecipe(recipeId, s), [recipeId]);
  if (loading) return <p role="status">Cargando proceso…</p>;
  if (error || !recipe) {
    return (
      <>
        <Alert tone="error" title="No pudimos abrir el proceso" assertive><p>{error}</p></Alert>
        <div className="actions">
          <button type="button" className="btn" onClick={reload}>Reintentar</button>
          <Link className="btn" to="/">Volver a Procesos</Link>
        </div>
      </>
    );
  }
  return <Wizard recipe={recipe} />;
}

function Wizard({ recipe }: { recipe: RecipeDetail }) {
  const navigate = useNavigate();
  const location = useLocation();
  const draft = getDraft(recipe.recipe_id);
  const up = useUploads({ recipeId: recipe.recipe_id, version: recipe.version, draft, inputs: recipe.inputs });
  const uploads = up.uploads;
  const [step, setStep] = useState<2 | 3>(() => {
    const wanted = (location.state as { step?: number } | null)?.step === 3;
    const s = summarize(recipe, draft.uploads);
    return wanted && s.blocks === 0 ? 3 : 2;
  });
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const submittingRef = useRef(false);
  const mounted = useRef(true);
  const h1 = useFocusHeading<HTMLHeadingElement>(step);

  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);

  const sum = summarize(recipe, uploads);
  const anyBusy = up.busy;
  const anyFailed = recipe.inputs.some((i) => up.failed(i.input_id));
  const missing = recipe.inputs.filter((i) => i.required && !uploads[i.input_id]?.length && !(up.items[i.input_id]?.length)).map((i) => i.label);
  const broken = recipe.inputs
    .filter((i) => up.failed(i.input_id) || (uploads[i.input_id] ?? []).some((u) => u.validation.status === 'invalid'))
    .map((i) => i.label);
  const canContinue = !anyBusy && !anyFailed && sum.blocks === 0;
  const continueReason = anyBusy ? 'Esperá a que termine la revisión de los archivos.'
    : missing.length ? `Falta cargar: ${missing.join(', ')}.`
    : broken.length ? `Hay archivos para reemplazar: ${broken.join(', ')}.` : null;

  async function submit() {
    if (submittingRef.current) return; // protección contra doble clic
    submittingRef.current = true;
    setSubmitting(true);
    setSubmitError(null);
    const key = (draft.idempotencyKey ??= newKey());
    try {
      const res = await api.createExecution({
        recipe_id: recipe.recipe_id,
        recipe_version: recipe.version,
        uploads: buildUploads(recipe.inputs, uploads),
        idempotency_key: key,
      });
      navigate(`/ejecuciones/${res.execution_id}`);
    } catch (e) {
      submittingRef.current = false;
      if (!mounted.current) return;
      setSubmitting(false);
      const code = e instanceof ApiError ? e.code : '';
      if (e instanceof ApiError && ['UPLOAD_EXPIRED', 'UPLOAD_INVALID', 'UPLOAD_NOT_FOUND', 'INPUT_MISSING', 'TOO_MANY_FILES'].includes(code)) {
        // Se descartan solo los archivos señalados y se vuelve a cargarlos; los demás se conservan.
        const handled = new Set<string>();
        for (const d of e.details) {
          const m = /^uploads\.([^[.]+)(?:\[(\d+)\])?$/.exec(d.field ?? '');
          if (!m) continue;
          const id = m[1] as string;
          const inp = recipe.inputs.find((i) => i.input_id === id);
          const idx = m[2] !== undefined ? Number(m[2]) : null;
          const list = uploads[id] ?? [];
          const msg = errorMessage(e, { file: idx !== null ? list[idx]?.original_filename : list[0]?.original_filename, source: inp?.label, max: d.max_files, count: list.length, excess: typeof d.max_files === 'number' ? list.length - d.max_files : undefined });
          if (code === 'TOO_MANY_FILES') up.setErr(id, msg);
          else up.discard(id, inp?.multiple ? idx : null, msg);
          handled.add(id);
        }
        if (handled.size === 0) setSubmitError(errorMessage(e));
        else setStep(2);
      } else {
        const params = e instanceof ApiError ? (e.details[0] as Record<string, unknown> | undefined) ?? {} : {};
        setSubmitError(errorMessage(e, params));
      }
    }
  }

  function goReview() {
    if (!canContinue) return;
    draft.idempotencyKey ??= newKey();
    setSubmitError(null);
    setStep(3);
  }

  const errorEntries = recipe.inputs.filter((i) => up.errors[i.input_id] || broken.includes(i.label));

  return (
    <>
      <p className="step-label">{recipe.display_name}</p>
      <h1 ref={h1} tabIndex={-1} data-testid="step-heading">{step === 2 ? 'Cargar archivos' : 'Revisar y procesar'}</h1>
      <Stepper current={step} />
      <div role="status" aria-live="polite" className="visually-hidden" data-testid="live-region">{up.announce}</div>

      {step === 2 && (
        <>
          {errorEntries.length > 0 && (
            <Alert tone="error" title="Hay archivos para corregir" testId="error-summary">
              <ul>
                {errorEntries.map((i) => (
                  <li key={i.input_id}><a href={`#zona-${i.input_id}`}>{i.label}</a></li>
                ))}
              </ul>
            </Alert>
          )}
          <UploadSection inputs={recipe.inputs} up={up} />
          <div className="actions">
            <Link className="btn" to="/">Volver</Link>
            <span className="spacer" />
            <button
              type="button"
              className="btn primary"
              aria-disabled={!canContinue}
              aria-describedby={continueReason ? 'motivo-continuar' : undefined}
              onClick={goReview}
              data-testid="continue-button"
            >
              Continuar
            </button>
          </div>
          {continueReason && <p className="reason" id="motivo-continuar" data-testid="continue-reason">{continueReason}</p>}
        </>
      )}

      {step === 3 && (
        <ReviewStep
          recipe={recipe}
          uploads={uploads}
          submitting={submitting}
          submitError={submitError}
          onBack={() => setStep(2)}
          onReplace={() => setStep(2)}
          onSubmit={() => void submit()}
        />
      )}
    </>
  );
}

/** `{input_id: id}` o, con varios archivos, `{input_id: [ids en orden de carga]}`. */
export function buildUploads(inputs: RecipeInput[], uploads: Record<string, Upload[]>): Record<string, string | string[]> {
  const out: Record<string, string | string[]> = {};
  for (const i of inputs) {
    const ups = uploads[i.input_id] ?? [];
    if (!ups.length) continue;
    out[i.input_id] = i.multiple ? ups.map((u) => u.upload_id) : (ups[0] as Upload).upload_id;
  }
  return out;
}
