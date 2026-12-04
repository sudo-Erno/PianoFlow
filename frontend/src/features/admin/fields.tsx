import { createContext, useContext, useId, type ReactNode } from 'react';
import type { RecipeError } from '../../api/adminTypes';
import type { RecipeDefinition } from '../../api/recipeDefinition';
import { stepOfPath } from './model';

export interface EditorCtxValue {
  def: RecipeDefinition;
  change: (fn: (d: RecipeDefinition) => void) => void;
  errors: RecipeError[];
  /** Un error se muestra si el paso ya se intentó avanzar o el campo fue tocado (evita pantallas rojas al empezar). */
  visible: (path: string) => boolean;
  touch: (path: string) => void;
  announce: (msg: string) => void;
  readOnly: boolean;
  /** Solicitud nueva en cada salto desde el resumen; abre los paneles que contienen el campo. */
  focusRequest?: { path: string };
}
export const EditorCtx = createContext<EditorCtxValue | null>(null);
export function useEditorCtx(): EditorCtxValue {
  const c = useContext(EditorCtx);
  if (!c) throw new Error('EditorCtx ausente');
  return c;
}

export function useFieldErrors(path: string, prefix = false): string[] {
  const { errors, visible } = useEditorCtx();
  return errors
    .filter((e) => (e.path === path || (prefix && e.path.startsWith(`${path}.`))) && visible(e.path))
    .map((e) => e.message_es);
}

interface ShellProps {
  path: string;
  label: string;
  hint?: string;
  required?: boolean;
  prefix?: boolean;
  hideLabel?: boolean;
  /** `fieldset` para grupos (radios, listas). */
  group?: boolean;
  children: (p: { id: string; describedBy: string | undefined; invalid: boolean }) => ReactNode;
}

export function Shell({ path, label, hint, required, prefix, group, hideLabel, children }: ShellProps) {
  const id = useId();
  const errs = useFieldErrors(path, prefix);
  const ids = [hint ? `${id}-h` : '', errs.length ? `${id}-e` : ''].filter(Boolean).join(' ') || undefined;
  const body = (
    <>
      {hint && <p className="hint" id={`${id}-h`}>{hint}</p>}
      {children({ id, describedBy: ids, invalid: errs.length > 0 })}
      {errs.length > 0 && (
        <ul className="field-error" id={`${id}-e`} data-testid={`err-${path}`}>
          {errs.map((m, i) => <li key={i}><span aria-hidden="true">✖ </span><span className="visually-hidden">Error: </span>{m}</li>)}
        </ul>
      )}
    </>
  );
  return group ? (
    <fieldset className="field" data-path={path} aria-describedby={ids}>
      <legend>{label}{required && <span aria-hidden="true"> *</span>}</legend>
      {body}
    </fieldset>
  ) : (
    <div className="field">
      <label htmlFor={id} className={hideLabel ? 'visually-hidden' : undefined}>{label}{required && <span aria-hidden="true"> *</span>}</label>
      {body}
    </div>
  );
}

export function TextField(p: {
  path: string; label: string; value: string | undefined; onChange: (v: string) => void; hint?: string;
  required?: boolean; hideLabel?: boolean; maxLength?: number; onBlur?: () => void; multiline?: boolean; disabled?: boolean; placeholder?: string;
}) {
  const { touch, readOnly } = useEditorCtx();
  return (
    <Shell path={p.path} label={p.label} hint={p.hint} required={p.required} hideLabel={p.hideLabel}>
      {({ id, describedBy, invalid }) => {
        const common = {
          id, 'data-path': p.path, value: p.value ?? '', maxLength: p.maxLength, disabled: p.disabled || readOnly,
          placeholder: p.placeholder, 'aria-describedby': describedBy, 'aria-invalid': invalid || undefined,
          onChange: (e: { target: { value: string } }) => { touch(p.path); p.onChange(e.target.value); },
          onBlur: () => { touch(p.path); p.onBlur?.(); },
        };
        return p.multiline ? <textarea rows={2} {...common} /> : <input type="text" {...common} />;
      }}
    </Shell>
  );
}

export function NumberField(p: {
  path: string; label: string; value: number | undefined; onChange: (v: number | undefined) => void;
  hint?: string; required?: boolean; hideLabel?: boolean; min?: number; max?: number;
}) {
  const { touch, readOnly } = useEditorCtx();
  return (
    <Shell path={p.path} label={p.label} hint={p.hint} required={p.required} hideLabel={p.hideLabel}>
      {({ id, describedBy, invalid }) => (
        <input
          id={id} type="number" data-path={p.path} min={p.min} max={p.max} disabled={readOnly}
          value={p.value ?? ''} aria-describedby={describedBy} aria-invalid={invalid || undefined}
          onChange={(e) => { touch(p.path); p.onChange(e.target.value === '' ? undefined : Number(e.target.value)); }}
          onBlur={() => touch(p.path)}
        />
      )}
    </Shell>
  );
}

export interface Opt { value: string; label: string; group?: string }

export function SelectField(p: {
  path: string; label: string; value: string | undefined; options: Opt[]; onChange: (v: string | undefined) => void;
  hint?: string; required?: boolean; hideLabel?: boolean; placeholder?: string;
}) {
  const { touch, readOnly } = useEditorCtx();
  const groups = Array.from(new Set(p.options.map((o) => o.group).filter((g): g is string => !!g)));
  const plain = p.options.filter((o) => !o.group);
  const known = p.options.some((o) => o.value === p.value);
  return (
    <Shell path={p.path} label={p.label} hint={p.hint} required={p.required} hideLabel={p.hideLabel}>
      {({ id, describedBy, invalid }) => (
        <select
          id={id} data-path={p.path} disabled={readOnly} value={p.value === undefined ? '' : p.value}
          aria-describedby={describedBy} aria-invalid={invalid || undefined}
          onChange={(e) => { touch(p.path); p.onChange(e.target.value === '' ? undefined : e.target.value); }}
          onBlur={() => touch(p.path)}
        >
          <option value="">{p.placeholder ?? 'Elegí una opción'}</option>
          {p.value !== undefined && p.value !== '' && !known && <option value={p.value}>{p.value} (ya no existe)</option>}
          {plain.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          {groups.map((g) => (
            <optgroup key={g} label={g}>
              {p.options.filter((o) => o.group === g).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </optgroup>
          ))}
        </select>
      )}
    </Shell>
  );
}

export function RadioGroup(p: {
  path: string; legend: string; value: string | undefined; options: { value: string; label: string; help?: string }[];
  onChange: (v: string) => void; required?: boolean; onHelp?: () => void; hint?: string;
}) {
  const { touch, readOnly } = useEditorCtx();
  return (
    <Shell path={p.path} label={p.legend} required={p.required} hint={p.hint} group>
      {({ describedBy }) => (
        <>
          {p.onHelp && <button type="button" className="link-btn" onClick={p.onHelp}>¿Qué significa?<span className="visually-hidden"> {p.legend}</span></button>}
          {p.options.map((o) => (
            <label key={o.value} className="radio">
              <input
                type="radio" name={p.path} value={o.value} checked={p.value === o.value} disabled={readOnly}
                aria-describedby={describedBy}
                onChange={() => { touch(p.path); p.onChange(o.value); }}
              />{' '}
              {o.label}
              {o.help && <small className="hint"> — {o.help}</small>}
            </label>
          ))}
        </>
      )}
    </Shell>
  );
}

export function CheckField(p: { label: string; checked: boolean; onChange: (v: boolean) => void; hint?: string; testId?: string; disabled?: boolean; path?: string }) {
  const { readOnly } = useEditorCtx();
  return (
    <div className="field">
      <label className="check">
        <input type="checkbox" checked={p.checked} disabled={readOnly || p.disabled} onChange={(e) => p.onChange(e.target.checked)} data-testid={p.testId} data-path={p.path} /> {p.label}
      </label>
      {p.hint && <p className="hint">{p.hint}</p>}
    </div>
  );
}

/** Lista de casillas para elegir varias columnas. */
export function CheckList(p: {
  path: string; legend: string; options: Opt[]; selected: string[]; onChange: (v: string[]) => void; hint?: string; required?: boolean;
}) {
  const { touch, readOnly } = useEditorCtx();
  return (
    <Shell path={p.path} label={p.legend} hint={p.hint} required={p.required} prefix group>
      {() => (
        <div className="checklist">
          {p.options.length === 0 && <p className="hint">No hay columnas para elegir todavía.</p>}
          {p.options.map((o) => (
            <label key={o.value} className="check">
              <input
                type="checkbox" checked={p.selected.includes(o.value)} disabled={readOnly}
                onChange={(e) => { touch(p.path); p.onChange(e.target.checked ? [...p.selected, o.value] : p.selected.filter((x) => x !== o.value)); }}
              /> {o.label}
            </label>
          ))}
        </div>
      )}
    </Shell>
  );
}

/** Subir / Bajar / Quitar con nombres accesibles. */
export function ItemButtons(p: {
  name: string; index: number; total: number; noun?: string;
  onUp: () => void; onDown: () => void; onRemove?: () => void; idBase?: string; removeLabel?: string;
}) {
  const { readOnly } = useEditorCtx();
  const noun = p.noun ?? '';
  return (
    <span className="row-actions">
      <button type="button" className="btn small" id={p.idBase ? `${p.idBase}-up` : undefined} aria-disabled={p.index === 0 || readOnly || undefined}
        aria-label={`Subir ${noun}“${p.name}” a la posición ${p.index}`} onClick={() => { if (p.index > 0 && !readOnly) p.onUp(); }}>▲ Subir</button>
      <button type="button" className="btn small" id={p.idBase ? `${p.idBase}-down` : undefined} aria-disabled={p.index === p.total - 1 || readOnly || undefined}
        aria-label={`Bajar ${noun}“${p.name}” a la posición ${p.index + 2}`} onClick={() => { if (p.index < p.total - 1 && !readOnly) p.onDown(); }}>▼ Bajar</button>
      {p.onRemove && (
        <button type="button" className="btn small" aria-disabled={readOnly || undefined} aria-label={`${p.removeLabel ?? 'Quitar'} ${noun}“${p.name}”`}
          onClick={() => { if (!readOnly) p.onRemove?.(); }}>Quitar</button>
      )}
    </span>
  );
}

export { stepOfPath };
