import { useId, useRef, useState } from 'react';
import type { RecipeInput } from '../api/types';
import type { Item } from '../features/executions/useUploads';
import { formatCount } from '../lib/format';
import { formatNumber } from '../messages/catalog';
import { IssueList } from './IssueList';

interface Props {
  input: RecipeInput;
  items: Item[];
  error: string | null;
  onAdd: (files: File[]) => void;
  onReplace: (key: string, file: File) => void;
  onRequestRemove: (key: string) => void;
  onMove: (key: string, dir: -1 | 1) => void;
}

function itemStatus(i: Item): { icon: string; text: string; bad: boolean } {
  if (i.state === 'uploading') return { icon: '↑', text: 'Subiendo…', bad: false };
  if (i.state === 'validating') return { icon: '…', text: 'Revisando…', bad: false };
  if (i.state === 'failed') return { icon: '✖', text: 'No se pudo subir', bad: true };
  const st = i.upload?.validation.status;
  if (st === 'invalid') return { icon: '✖', text: 'Con errores', bad: true };
  if (st === 'valid_with_warnings') return { icon: '⚠', text: 'Correcto con advertencias', bad: false };
  return { icon: '✔', text: 'Correcto', bad: false };
}

/** Zona de carga de una fuente que acepta varios archivos: lista numerada en orden de carga (= orden de apilado). */
export function MultiUploadZone({ input, items, error, onAdd, onReplace, onRequestRemove, onMove }: Props) {
  const uid = useId();
  const addRef = useRef<HTMLInputElement>(null);
  const repRef = useRef<HTMLInputElement>(null);
  const repKey = useRef<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const id = input.input_id;
  const max = input.multiple?.max_files ?? 1;
  const atMax = items.length >= max;
  const busy = items.some((i) => i.state === 'uploading' || i.state === 'validating');
  const bad = items.map((i, n) => ({ i, n })).filter((x) => itemStatus(x.i).bad);
  const okRows = items.reduce((a, i) => a + (i.upload && i.upload.validation.status !== 'invalid' ? (i.upload.validation.row_count ?? 0) : 0), 0);
  const parts: string[] = [];
  if (items.length === 0) parts.push('Falta cargar');
  else parts.push(`${items.length} ${items.length === 1 ? 'archivo cargado' : 'archivos cargados'}`);
  if (busy) parts.push('revisando…');
  if (bad.length) parts.push(`${bad.length} con error`);
  const stateText = bad.length && !busy ? `Error: ${bad.length === 1 ? '1 archivo para corregir' : `${bad.length} archivos para corregir`}` : parts.join(' · ');
  const titleId = `${uid}-t`;

  return (
    <section className="card source" id={`zona-${id}`} aria-labelledby={titleId} data-testid={`source-${id}`}>
      <div className="source-head">
        <h2 id={titleId}>{input.label}</h2>
        <span>{input.required ? 'Obligatorio' : 'Opcional'} · hasta {max} archivos</span>
      </div>
      <p role="status" aria-live="polite" data-testid={`state-${id}`}>Estado: {stateText}</p>

      <div
        className={`dropzone${dragging ? ' dragging' : ''}`}
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          const fs = Array.from(e.dataTransfer?.files ?? []);
          if (fs.length) onAdd(fs);
        }}
        data-testid={`dropzone-${id}`}
      >
        <span>
          Arrastrá uno o más archivos acá<br />
          <small>Formato admitido: {input.formats.map((f) => `.${f}`).join(', ')} · Máximo: {max} archivos</small>
        </span>
        <button
          type="button"
          className="btn"
          aria-disabled={atMax || undefined}
          aria-describedby={atMax ? `${uid}-max` : undefined}
          onClick={() => { if (!atMax) addRef.current?.click(); }}
          data-testid={`pick-${id}`}
        >
          Agregar archivos<span className="visually-hidden"> a {input.label}</span>
        </button>
        <input
          ref={addRef} type="file" multiple className="visually-hidden" tabIndex={-1} accept={input.accept}
          aria-label={`Archivos para ${input.label}`} data-testid={`file-input-${id}`}
          onChange={(e) => { const fs = Array.from(e.target.files ?? []); e.target.value = ''; if (fs.length) onAdd(fs); }}
        />
        <input
          ref={repRef} type="file" className="visually-hidden" tabIndex={-1} accept={input.accept}
          aria-label={`Archivo de reemplazo para ${input.label}`} data-testid={`replace-input-${id}`}
          onChange={(e) => {
            const f = e.target.files?.[0];
            e.target.value = '';
            if (f && repKey.current) onReplace(repKey.current, f);
          }}
        />
      </div>
      {atMax && <p className="reason" id={`${uid}-max`} data-testid={`max-${id}`}>Ya cargaste el máximo: {max} archivos.</p>}

      {error && (
        <div role="alert" className="alert tone-error" data-testid={`error-${id}`}>
          <span aria-hidden="true">✖</span>
          <div><p className="alert-title">Error:</p><p>{error}</p></div>
        </div>
      )}

      {items.length > 0 && (
        <>
          <p id={`${uid}-lst`}>Archivos (se procesan en este orden):</p>
          <ol className="file-list" aria-labelledby={`${uid}-lst`} data-testid={`list-${id}`}>
            {items.map((i, n) => {
              const st = itemStatus(i);
              const locked = i.state === 'uploading' || i.state === 'validating';
              const rows = i.upload?.validation.row_count;
              const iid = `mv-${i.key}`;
              return (
                <li key={i.key} data-testid={`item-${id}-${n + 1}`} data-state={st.bad ? 'error' : i.state}>
                  <div className="file-row">
                    <span>
                      <strong>{i.name}</strong>{' '}
                      <span data-testid={`item-state-${id}-${n + 1}`}><span aria-hidden="true">{st.icon}</span> {st.text}{rows != null && !st.bad ? ` · ${formatCount(rows)}` : ''}</span>
                    </span>
                    <span className="row-actions">
                      <button type="button" className="btn small" id={`${iid}-up`} aria-disabled={n === 0 || locked || undefined}
                        aria-label={`Subir “${i.name}” a la posición ${n}`}
                        onClick={() => { if (n > 0 && !locked) onMove(i.key, -1); }} data-testid={`up-${id}-${n + 1}`}>▲<span className="visually-hidden"> Subir</span></button>
                      <button type="button" className="btn small" id={`${iid}-down`} aria-disabled={n === items.length - 1 || locked || undefined}
                        aria-label={`Bajar “${i.name}” a la posición ${n + 2}`}
                        onClick={() => { if (n < items.length - 1 && !locked) onMove(i.key, 1); }} data-testid={`down-${id}-${n + 1}`}>▼<span className="visually-hidden"> Bajar</span></button>
                      <button type="button" className="btn small" aria-disabled={locked || undefined}
                        aria-label={`Reemplazar “${i.name}” (archivo ${n + 1} de ${items.length})`}
                        onClick={() => { if (!locked) { repKey.current = i.key; repRef.current?.click(); } }} data-testid={`replace-${id}-${n + 1}`}>Reemplazar</button>
                      <button type="button" className="btn small" aria-disabled={locked || undefined}
                        aria-label={`Quitar “${i.name}” (archivo ${n + 1} de ${items.length})`}
                        onClick={() => { if (!locked) onRequestRemove(i.key); }} data-testid={`remove-${id}-${n + 1}`}>Quitar</button>
                    </span>
                  </div>
                  {i.error && <p className="reason" data-testid={`item-error-${id}-${n + 1}`}>{i.error}</p>}
                  {i.upload && (
                    <IssueList
                      issues={i.upload.validation.issues}
                      ctx={{ file: i.upload.original_filename, source: input.label, sheet: i.upload.validation.sheet_name ?? undefined }}
                      testId={`issues-${id}-${n + 1}`}
                    />
                  )}
                </li>
              );
            })}
          </ol>
          <p data-testid={`total-${id}`}>Total: {formatNumber(okRows)} filas en archivos correctos</p>
          {bad.length > 0 && !busy && (
            <p className="reason" data-testid={`blocked-${id}`}>
              <span aria-hidden="true">✖</span> No se puede continuar hasta resolver “{bad[0]?.i.name}” (archivo {(bad[0]?.n ?? 0) + 1} de {items.length} en «{input.label}»).
            </p>
          )}
        </>
      )}

      <details className="help">
        <summary>¿Qué archivo tengo que subir?</summary>
        <p>{input.help}</p>
        <p>Subí todos los archivos con la misma estructura; se juntan en el orden de esta lista.</p>
        {input.example_filename && <p>Ejemplo de nombre: {input.example_filename}</p>}
        {input.sheet_hint && <p>Hoja esperada: “{input.sheet_hint}”</p>}
      </details>
    </section>
  );
}
