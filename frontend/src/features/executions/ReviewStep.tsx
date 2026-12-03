import type { RecipeDetail, Upload } from '../../api/types';
import { IssueList } from '../../components/IssueList';
import { formatCount, formatPeriod } from '../../lib/format';

export interface ReviewSummary { blocks: number; warnings: number; ok: number; reasons: string[] }

export function summarize(recipe: RecipeDetail, uploads: Record<string, Upload[]>): ReviewSummary {
  let blocks = 0, warnings = 0, ok = 0;
  const reasons: string[] = [];
  for (const inp of recipe.inputs) {
    const ups = uploads[inp.input_id] ?? [];
    if (ups.length === 0) {
      if (inp.required) { blocks += 1; reasons.push(`Falta cargar «${inp.label}».`); }
      continue;
    }
    const isBad = (u: Upload) => u.validation.status === 'invalid' || u.validation.issues.some((i) => i.severity === 'blocking');
    if (ups.some((u) => u.validation.status === 'validating')) {
      blocks += 1;
      reasons.push(`«${inp.label}» se está revisando todavía.`);
    } else if (ups.some(isBad)) {
      blocks += 1;
      reasons.push(`«${inp.label}» tiene errores que hay que corregir.`);
    } else if (ups.some((u) => u.validation.status === 'valid_with_warnings')) warnings += 1;
    else ok += 1;
  }
  return { blocks, warnings, ok, reasons };
}

interface Props {
  recipe: RecipeDetail;
  uploads: Record<string, Upload[]>;
  submitting: boolean;
  submitError: string | null;
  onBack: () => void;
  onReplace: (inputId: string) => void;
  onSubmit: () => void;
}

export function ReviewStep({ recipe, uploads, submitting, submitError, onBack, onReplace, onSubmit }: Props) {
  const sum = summarize(recipe, uploads);
  const blocked = sum.blocks > 0;
  const disabled = blocked || submitting;
  const plural = (n: number, a: string, b: string) => `${n} ${n === 1 ? a : b}`;
  const summaryText = `${plural(sum.blocks, 'bloqueo', 'bloqueos')} · ${plural(sum.warnings, 'advertencia', 'advertencias')} · ${plural(sum.ok, 'archivo correcto', 'archivos correctos')}`;
  const reason = blocked ? `Hay ${plural(sum.blocks, 'bloqueo', 'bloqueos')} para resolver antes de procesar. ${sum.reasons.join(' ')}` : null;

  return (
    <section aria-label="Revisión de archivos">
      <p role="status" aria-live="polite" data-testid="review-summary"><strong>Resumen de validación:</strong> {summaryText}</p>
      {recipe.inputs.map((inp) => {
        const ups = uploads[inp.input_id] ?? [];
        const up = ups[0];
        const bad = ups.length === 0 || ups.some((u) => u.validation.status === 'invalid' || u.validation.issues.some((i) => i.severity === 'blocking'));
        const warn = ups.some((u) => u.validation.status === 'valid_with_warnings');
        const label = ups.length === 0 ? '○ Falta cargar' : bad ? '✖ Bloqueo' : warn ? '⚠ Con advertencias' : '✔ Correcto';
        const totalRows = ups.every((u) => u.validation.row_count != null) ? ups.reduce((a, u) => a + (u.validation.row_count ?? 0), 0) : null;
        return (
          <div key={inp.input_id} className="card source" data-testid={`review-${inp.input_id}`}>
            <h2>{inp.label}</h2>
            {inp.multiple && ups.length > 0 ? (
              <ol data-testid={`review-files-${inp.input_id}`}>
                {ups.map((u) => <li key={u.upload_id}>{u.original_filename} · {formatCount(u.validation.row_count)}</li>)}
              </ol>
            ) : up && <p className="file-line"><strong>{up.original_filename}</strong></p>}
            <p>Estado: {label}</p>
            {up && (
              <p>
                {inp.multiple ? `${ups.length} ${ups.length === 1 ? 'archivo' : 'archivos'} · ` : ''}Filas detectadas: {formatCount(totalRows, 'filas').replace(/ filas?$/, '')} · Período: {formatPeriod(up.validation.period)}
              </p>
            )}
            {ups.map((u) => (
              <IssueList key={u.upload_id} issues={u.validation.issues} ctx={{ file: u.original_filename, source: inp.label, sheet: u.validation.sheet_name ?? undefined }} />
            ))}
            {bad && (
              <button type="button" className="btn small" onClick={() => onReplace(inp.input_id)}>
                {ups.length ? 'Resolver archivos' : 'Cargar archivo'}<span className="visually-hidden"> de {inp.label}</span>
              </button>
            )}
          </div>
        );
      })}

      <p>
        Se va a procesar: {recipe.inputs.filter((i) => uploads[i.input_id]?.length).map((i) => {
          const ups = uploads[i.input_id] ?? [];
          const rows = ups.every((u) => u.validation.row_count != null) ? ups.reduce((a, u) => a + (u.validation.row_count ?? 0), 0) : null;
          return `${i.label} ${ups.length > 1 ? `${ups.length} archivos, ` : ''}${formatCount(rows)}`;
        }).join(' · ')}
      </p>

      {submitError && (
        <div role="alert" className="alert tone-error" data-testid="submit-error">
          <span aria-hidden="true">✖</span><div><p className="alert-title">Error:</p><p>{submitError}</p></div>
        </div>
      )}

      <div className="actions">
        <button type="button" className="btn" onClick={onBack}>Volver a cargar archivos</button>
        <span className="spacer" />
        <button
          type="button"
          className="btn primary"
          aria-disabled={disabled}
          aria-describedby={reason ? 'motivo-procesar' : undefined}
          onClick={() => { if (!disabled) onSubmit(); }}
          data-testid="process-button"
        >
          {submitting ? 'Procesando…' : 'Procesar archivos'}
        </button>
      </div>
      {reason && <p className="reason" id="motivo-procesar" data-testid="process-reason">Motivo: {reason}</p>}
    </section>
  );
}
