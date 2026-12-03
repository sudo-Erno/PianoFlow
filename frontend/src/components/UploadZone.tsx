import { useEffect, useId, useRef, useState } from 'react';
import type { RecipeInput, Upload } from '../api/types';
import { formatCount } from '../lib/format';
import { IssueList } from './IssueList';

export type ZoneBusy = 'uploading' | 'validating' | null;

interface Props {
  input: RecipeInput;
  upload?: Upload;
  busy: ZoneBusy;
  error: string | null;
  fileName?: string;
  onFile: (file: File) => void;
  onRemove: () => void;
  /** El padre pide confirmación; con `file` (arrastrado) sube ese archivo al confirmar, sin él abre el selector. */
  onRequestReplace: (file?: File) => void;
  /** El padre invoca esta ref para abrir el selector tras confirmar. */
  registerOpen: (open: () => void) => void;
}

function stateLabel(upload: Upload | undefined, busy: ZoneBusy): { text: string; icon: string } {
  if (busy === 'uploading') return { text: 'Subiendo…', icon: '↑' };
  if (busy === 'validating') return { text: 'Revisando…', icon: '…' };
  if (!upload) return { text: 'Falta cargar', icon: '○' };
  switch (upload.validation.status) {
    case 'valid': return { text: 'Cargado', icon: '✔' };
    case 'valid_with_warnings': return { text: 'Cargado con advertencias', icon: '⚠' };
    case 'invalid': return { text: 'Con errores: hay que reemplazarlo', icon: '✖' };
    default: return { text: 'Revisando…', icon: '…' };
  }
}

export function UploadZone({ input, upload, busy, error, fileName, onFile, onRemove, onRequestReplace, registerOpen }: Props) {
  const uid = useId();
  const fileRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  useEffect(() => { registerOpen(() => fileRef.current?.click()); });
  const st = stateLabel(upload, busy);
  const locked = busy !== null;
  const titleId = `${uid}-title`;
  const stateId = `${uid}-state`;
  const issueCtx = { file: upload?.original_filename, source: input.label, sheet: upload?.validation.sheet_name ?? undefined };
  const maxMb = Math.round(input.max_size_bytes / 1048576);

  function pick() {
    if (locked) return;
    if (upload) onRequestReplace();
    else fileRef.current?.click();
  }

  return (
    <section className="card source" id={`zona-${input.input_id}`} aria-labelledby={titleId} data-testid={`source-${input.input_id}`}>
      <div className="source-head">
        <h2 id={titleId}>{input.label}</h2>
        <span>{input.required ? 'Obligatorio' : 'Opcional'}</span>
      </div>
      <p id={stateId} role="status" aria-live="polite" data-testid={`state-${input.input_id}`}>
        Estado: <span aria-hidden="true">{st.icon}</span> {busy === 'uploading' && fileName ? `Subiendo “${fileName}”…` : busy === 'validating' && fileName ? `Revisando “${fileName}”…` : st.text}
      </p>

      {upload && (
        <p className="file-line" data-testid={`file-${input.input_id}`}>
          <strong>{upload.original_filename}</strong>
          {upload.validation.row_count != null && <> · {formatCount(upload.validation.row_count)} detectadas</>}
        </p>
      )}

      <div
        className={`dropzone${dragging ? ' dragging' : ''}`}
        aria-disabled={locked || undefined}
        onDragOver={(e) => { e.preventDefault(); if (!locked) setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          const f = e.dataTransfer?.files?.[0];
          if (locked || !f) return;
          if (upload) onRequestReplace(f);
          else onFile(f);
        }}
        onClick={(e) => { if ((e.target as HTMLElement).closest('button')) return; pick(); }}
        data-testid={`dropzone-${input.input_id}`}
      >
        <span>{upload ? 'Para cambiar el archivo, usá el botón.' : 'Arrastrá el archivo acá'}<br />
          <small>Formato admitido: {input.formats.map((f) => `.${f}`).join(', ')} · Tamaño máximo: {maxMb} MB</small>
        </span>
        <button
          type="button"
          className="btn"
          aria-disabled={locked || undefined}
          aria-describedby={stateId}
          onClick={() => pick()}
          data-testid={`pick-${input.input_id}`}
        >
          {upload ? 'Reemplazar archivo' : 'Elegir archivo'}
          <span className="visually-hidden"> para {input.label}</span>
        </button>
        {upload && (
          <button type="button" className="btn" aria-disabled={locked || undefined} onClick={() => { if (!locked) onRemove(); }} data-testid={`remove-${input.input_id}`}>
            Quitar archivo<span className="visually-hidden"> de {input.label}</span>
          </button>
        )}
        <input
          ref={fileRef}
          type="file"
          className="visually-hidden"
          tabIndex={-1}
          accept={input.accept}
          aria-label={`Archivo para ${input.label}`}
          data-testid={`file-input-${input.input_id}`}
          onChange={(e) => {
            const f = e.target.files?.[0];
            e.target.value = '';
            if (f) onFile(f);
          }}
        />
      </div>

      {error && (
        <div role="alert" className="alert tone-error" data-testid={`error-${input.input_id}`}>
          <span aria-hidden="true">✖</span>
          <div><p className="alert-title">Error:</p><p>{error}</p></div>
        </div>
      )}
      {upload && <IssueList issues={upload.validation.issues} ctx={issueCtx} testId={`issues-${input.input_id}`} />}

      <details className="help">
        <summary>¿Qué archivo tengo que subir?</summary>
        <p>{input.help}</p>
        {input.example_filename && <p>Ejemplo de nombre: {input.example_filename}</p>}
        {input.sheet_hint && <p>Hoja esperada: “{input.sheet_hint}”</p>}
      </details>
    </section>
  );
}
