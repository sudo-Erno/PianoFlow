import { useId, useState } from 'react';
import type { Normalizer } from '../../api/recipeDefinition';
import {
  applyNormalizers, catalogInfo, NORMALIZER_CATALOG, normalizerFn, normalizerIssue, normalizerObj, type ParamKind,
} from '../../lib/normalizers';
import { ItemButtons, useEditorCtx } from './fields';

const PARAM_LABEL: Record<ParamKind, string> = {
  chars: 'Caracteres a quitar', find: 'Texto a buscar', with: 'Reemplazar por', length: 'Largo', char: 'Carácter de relleno',
};
const PARAM_HINT: Partial<Record<ParamKind, string>> = {
  chars: 'Escribí los caracteres a quitar, por ejemplo - . /',
  find: 'Se reemplazan todas las apariciones, tal cual lo escribas.',
  with: 'Dejalo vacío para quitar el texto.',
  char: 'Un solo carácter. Si lo dejás vacío se usa 0.',
};

const NO_PARAMS = NORMALIZER_CATALOG.filter((n) => n.params.length === 0);
const WITH_PARAMS = NORMALIZER_CATALOG.filter((n) => n.params.length > 0);
const REMOVE_HYPHENS: Normalizer = { fn: 'remove_chars', chars: '-' };

const sameRule = (a: Normalizer, b: Normalizer) => {
  const left = normalizerObj(a); const right = normalizerObj(b);
  return [...new Set([...Object.keys(left), ...Object.keys(right)])].every((key) => left[key] === right[key]);
};

function newParamNormalizer(fn: string): Normalizer {
  switch (fn) {
    case 'remove_chars': return { fn, chars: '' };
    case 'replace': return { fn, find: '', with: '' };
    case 'pad_left': return { fn, length: 0 as number, char: '0' } as Normalizer;
    default: return { fn, length: 0 as number } as Normalizer;
  }
}

function ParamInput({ n, kind, onSet, label, path }: { n: Normalizer; kind: ParamKind; onSet: (v: string | number | undefined) => void; label: string; path?: string }) {
  const id = useId();
  const { readOnly } = useEditorCtx();
  const o = normalizerObj(n);
  const numeric = kind === 'length';
  const raw = o[kind];
  const value = raw === undefined ? '' : numeric ? (raw === 0 ? '' : String(raw)) : String(raw);
  return (
    <div className="field">
      <label htmlFor={id}>{PARAM_LABEL[kind]}<span className="visually-hidden"> de la limpieza {label}</span></label>
      {PARAM_HINT[kind] && <p className="hint" id={`${id}-h`}>{PARAM_HINT[kind]}</p>}
      <input
        id={id} data-path={path} type={numeric ? 'number' : 'text'} min={numeric ? 1 : undefined} disabled={readOnly} value={value}
        aria-describedby={PARAM_HINT[kind] ? `${id}-h` : undefined}
        maxLength={kind === 'char' ? 2 : kind === 'chars' ? 40 : numeric ? undefined : 100}
        onChange={(e) => onSet(numeric ? (e.target.value === '' ? 0 : Number(e.target.value)) : e.target.value)}
      />
    </div>
  );
}

/**
 * Editor de limpiezas: lista ordenada (se aplican de arriba hacia abajo), parámetros y vista previa con un ejemplo
 * que escribe el administrador. Nunca usa datos reales.
 */
export function CleaningEditor(p: {
  legend: string; value: Normalizer[] | undefined; onChange: (v: Normalizer[] | undefined) => void; hint?: string; testId?: string; path?: string; maxRules?: number;
}) {
  const { readOnly, announce } = useEditorCtx();
  const id = useId();
  const list = p.value ?? [];
  const maxRules = p.maxRules ?? 20;
  const [sample, setSample] = useState('');
  const emit = (next: Normalizer[]) => p.onChange(next.length ? next : undefined);
  const move = (i: number, d: -1 | 1) => {
    const next = [...list];
    [next[i], next[i + d]] = [next[i + d] as Normalizer, next[i] as Normalizer];
    emit(next);
    announce(`Limpieza movida a la posición ${i + d + 1} de ${next.length}.`);
  };
  const setParam = (i: number, k: ParamKind, v: string | number | undefined) => {
    const next = list.map((n, j) => (j === i ? ({ ...normalizerObj(n), [k]: v } as unknown as Normalizer) : n));
    emit(next);
  };
  const label = (n: Normalizer) => catalogInfo(normalizerFn(n))?.label ?? normalizerFn(n);
  const preview = applyNormalizers(sample, list);
  const issues = list.map(normalizerIssue);
  return (
    <fieldset className="field cleaning" data-testid={p.testId} data-path={p.path}>
      <legend>{p.legend}</legend>
      {p.hint && <p className="hint">{p.hint}</p>}
      <p className="hint">Se aplican en el orden de la lista, de arriba hacia abajo.</p>
      <fieldset className="field">
        <legend>Limpiezas disponibles</legend>
        <div className="field">
          <label className="check">
            <input type="checkbox" checked={list.some((n) => sameRule(n, REMOVE_HYPHENS))}
              disabled={readOnly || (list.length >= maxRules && !list.some((n) => sameRule(n, REMOVE_HYPHENS)))}
              onChange={(e) => emit(e.target.checked ? [...list, REMOVE_HYPHENS] : list.filter((n) => !sameRule(n, REMOVE_HYPHENS)))} /> Quitar guiones
          </label>
          <p className="hint">Ejemplo: “AB-001” → “AB001”</p>
        </div>
        {NO_PARAMS.map((n) => (
          <div className="field" key={n.fn}>
            <label className="check">
              <input
                type="checkbox" disabled={readOnly || (list.length >= maxRules && !list.some((x) => normalizerFn(x) === n.fn))} checked={list.some((x) => normalizerFn(x) === n.fn)}
                onChange={(e) => {
                  if (e.target.checked) emit([...list, n.fn as Normalizer]);
                  else emit(list.filter((x) => normalizerFn(x) !== n.fn));
                }}
              /> {n.label}
            </label>
            <p className="hint">Ejemplo: {n.example}</p>
          </div>
        ))}
        <p className="hint">Limpiezas con datos para completar (se pueden agregar más de una vez):</p>
        <div className="row-actions">
          {WITH_PARAMS.map((n) => (
            <button key={n.fn} type="button" className="btn small" disabled={readOnly || list.length >= maxRules}
              onClick={() => { emit([...list, newParamNormalizer(n.fn)]); announce(`Se agregó la limpieza ${n.label}.`); }}>
              Agregar: {n.label}
            </button>
          ))}
        </div>
      </fieldset>
      {list.length === 0
        ? <p className="hint" data-testid="cleaning-empty">Sin limpiezas: los valores se usan tal como vienen.</p>
        : (
          <ol className="cleaning-list" data-testid="cleaning-list">
            {list.map((n, i) => {
              const info = catalogInfo(normalizerFn(n));
              const iss = issues[i];
              return (
                <li key={i} data-testid={`cleaning-${i}`} data-path={p.path ? `${p.path}.${i}` : undefined}>
                  <strong>{i + 1}. {label(n)}</strong>
                  {info?.params.map((k) => (
                    <ParamInput key={k} n={n} kind={k} path={p.path ? `${p.path}.${i}.${k}` : undefined} label={`n.º ${i + 1}`} onSet={(v) => setParam(i, k, v)} />
                  ))}
                  {iss && <p className="field-error" role="alert"><span aria-hidden="true">✖ </span>{iss}</p>}
                  <ItemButtons name={`n.º ${i + 1}`} noun="la limpieza " index={i} total={list.length} onUp={() => move(i, -1)} onDown={() => move(i, 1)}
                    onRemove={() => { emit(list.filter((_, j) => j !== i)); announce('Limpieza quitada.'); }} />
                </li>
              );
            })}
          </ol>
        )}
      <div className="field">
        <label htmlFor={`${id}-s`}>Probá con un ejemplo</label>
        <p className="hint">Escribí un valor inventado para ver cómo queda. No uses datos reales.</p>
        <input id={`${id}-s`} type="text" value={sample} maxLength={100} aria-describedby={`${id}-r`} onChange={(e) => setSample(e.target.value)} />
        <p id={`${id}-r`} className="hint" aria-live="polite" data-testid="cleaning-preview">
          {sample === '' && list.length === 0 ? '' : issues.some(Boolean)
            ? 'Completá los datos de las limpiezas para ver el resultado.'
            : <>Antes: “{sample}” → Después: {preview === null ? 'sin dato (vacío)' : `“${preview}”`}</>}
        </p>
      </div>
    </fieldset>
  );
}
