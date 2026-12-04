import { useEffect, useState } from 'react';
import type {
  AggregateDef, CalculateDef, ColType, ConstantDef, FillNullDef, ConditionDef, ConditionOp, DedupDef, Expr, FilterDef, JoinDef, NormalizeDef, Normalizer, Operand, StepDef, UnionDef,
} from '../../api/recipeDefinition';
import { Dialog } from '../../components/Dialog';
import {
  CheckField, CheckList, ItemButtons, NumberField, RadioGroup, SelectField, Shell, TextField, useEditorCtx, type Opt,
} from './fields';
import { CleaningEditor } from './CleaningEditor';
import {
  availableDatasets, datasetLabel, isReported, isSameNameKey, keyAppliesToResult, keyCompare, keyLeft, keyRight, makeKey, MAX_KEYS, renameFromLabel,
  schemaMap, setReported, slugId, stepName, uniqueName, type ColInfo,
} from './model';

export function useStep<T extends StepDef>(ix: number) {
  const { def, change } = useEditorCtx();
  const step = def.steps[ix] as T;
  const set = (fn: (s: T) => void) => change((d) => fn(d.steps[ix] as T));
  const sm = schemaMap(def);
  const cols = (id: string | undefined): ColInfo[] => (id ? sm.get(id) ?? [] : []);
  const datasets: Opt[] = availableDatasets(def, ix).map((o) => ({ value: o.id, label: o.label, group: o.kind === 'source' ? 'Fuentes' : 'Resultados de pasos anteriores' }));
  return { def, change, step, set, cols, datasets, p: `steps.${ix}` };
}
const TYPE_NAME: Record<ColType, string> = { string: 'texto', integer: 'número entero', decimal: 'importe', date: 'fecha' };
const colOpts = (cs: ColInfo[]): Opt[] => cs.map((c) => ({ value: c.name, label: c.label === c.name ? c.name : `${c.label} (${c.name})` }));

function NameField({ ix }: { ix: number }) {
  const { step, set, change, p } = useStep(ix);
  return (
    <TextField path={`${p}.label`} label="Nombre del paso" required maxLength={60} value={step.label} placeholder="Por ejemplo: Cruce con turnos"
      onChange={(v) => set((s) => { s.label = v; })} onBlur={() => change((d) => renameFromLabel(d, 'step', ix))} />
  );
}

// ---------- Cruzar ----------
type HelpTopic = 'how' | 'cardinality' | 'unmatched' | 'duplicate';

function HelpExample({ topic, a, b, value }: { topic: HelpTopic; a: string; b: string; value?: string }) {
  const T: Record<HelpTopic, { title: string; body: Record<string, string>; fallback: string }> = {
    how: {
      title: `¿Qué hacer con las filas de «${a}» que no encuentran pareja en «${b}»?`,
      fallback: `Ejemplo inventado: «${a}» tiene las operaciones A1, A2 y A3; «${b}» solo tiene A1 y A3.`,
      body: {
        left: `Conservar todas: el resultado tiene A1, A2 y A3. A2 queda con los datos de «${b}» vacíos y se informa en «Inconsistencias».`,
        inner: `Conservar solo las que coinciden: el resultado tiene A1 y A3. A2 desaparece del resultado; por eso conviene que se informe en «Inconsistencias».`,
      },
    },
    cardinality: {
      title: `¿Cuántas filas de «${b}» puede tener cada fila de «${a}»?`,
      fallback: `Ejemplo inventado: la operación A1 aparece una vez en «${a}». ¿Cuántas veces puede aparecer en «${b}»?`,
      body: {
        'N:1': `Como máximo una: si A1 aparece dos veces en «${b}», hay una repetición para revisar.`,
        '1:1': `Una sola en cada lado: A1 tiene que aparecer una vez en «${a}» y una vez en «${b}».`,
        '1:N': `Puede haber varias en «${b}»: A1 puede aparecer más de una vez en «${b}», pero una sola vez en «${a}».`,
      },
    },
    unmatched: {
      title: `¿Qué hacer cuando una fila de «${a}» no encuentra pareja?`,
      fallback: 'Ejemplo inventado: la operación A2 no está en el otro archivo.',
      body: {
        report: 'Avisar y seguir: el proceso termina «con observaciones» y A2 queda en «Inconsistencias».',
        error: 'Frenar el proceso: el operador no puede procesar hasta que se corrija el archivo.',
      },
    },
    duplicate: {
      title: `¿Qué hacer si la columna en común está repetida en «${b}»?`,
      fallback: `Ejemplo inventado: A1 aparece dos veces en «${b}».`,
      body: {
        report: 'Avisar y seguir: no se usan esas filas repetidas para completar datos y quedan en «Inconsistencias».',
        error: 'Frenar el proceso: el operador no puede procesar.',
      },
    },
  };
  const t = T[topic];
  return (
    <>
      <p>{t.fallback}</p>
      {Object.entries(t.body).map(([k, v]) => (
        <p key={k} data-testid={`help-${k}`} className={k === value ? 'strong' : undefined}>{k === value ? '▶ ' : ''}{v}</p>
      ))}
      <p className="hint">(Datos inventados solo para explicar.)</p>
    </>
  );
}

export function JoinForm({ ix }: { ix: number }) {
  const { def, change, step: s, set, cols, datasets, p } = useStep<JoinDef>(ix);
  const { readOnly } = useEditorCtx();
  const [help, setHelp] = useState<HelpTopic | null>(null);
  const a = datasetLabel(def, s.left) || 'los datos principales';
  const b = datasetLabel(def, s.right) || 'el otro archivo';
  const lc = cols(s.left); const rc = cols(s.right);
  const sameName = lc.filter((c) => rc.some((r) => r.name === c.name && r.type === c.type));
  const keyNames = new Set(s.on.map(keyRight));
  const nonKey = rc.filter((c) => !keyNames.has(c.name));
  const sel = s.right_columns ? s.right_columns.filter((n) => nonKey.some((c) => c.name === n)) : nonKey.map((c) => c.name);
  const includedKeys = (s.right_columns ?? []).filter((n) => keyNames.has(n));
  const colLabel = (cs: ColInfo[], n: string) => cs.find((c) => c.name === n)?.label || n;
  const typeOf = (cs: ColInfo[], n: string) => cs.find((c) => c.name === n)?.type;
  const [cmpOpen, setCmpOpen] = useState<number[]>([]);
  const setKey = (i: number, left: string, right: string, compare?: Normalizer[],
    applyToResult = keyCompare(s.on[i]!)?.length ? keyAppliesToResult(s.on[i]!) : true) => set((x) => {
    const lt = typeOf(lc, left); const rt = typeOf(rc, right);
    const keepCmp = lt === 'string' && rt === 'string' ? compare : undefined;
    x.on[i] = makeKey(left, right, keepCmp, applyToResult);
  });
  const toggleSame = (name: string, on: boolean) => set((x) => {
    if (on) { if (x.on.length < MAX_KEYS && !x.on.some((k) => isSameNameKey(k, name))) x.on.push(makeKey(name, name)); }
    else x.on = x.on.filter((k) => !(isSameNameKey(k, name) && !keyCompare(k)?.length));
  });
  const withTypes = (cs: ColInfo[], only?: ColType): Opt[] => cs.filter((c) => !only || !c.type || c.type === only)
    .map((c) => ({ value: c.name, label: `${c.label} (${c.type ? TYPE_NAME[c.type] : 'sin tipo'})` }));
  const helpValue = help === 'how' ? s.how : help === 'cardinality' ? s.cardinality : help === 'unmatched' ? s.on_unmatched : s.on_duplicate_key;
  return (
    <div className="step-form">
      <NameField ix={ix} />
      <SelectField path={`${p}.left`} label="Datos principales (los que querés conservar)" required value={s.left} options={datasets.filter((o) => o.value !== s.right)}
        onChange={(v) => set((x) => { x.left = v; x.on = []; delete x.right_columns; })} />
      <SelectField path={`${p}.right`} label="Buscar los datos en" required value={s.right} options={datasets.filter((o) => o.value !== s.left)}
        onChange={(v) => set((x) => { x.right = v; x.on = []; delete x.right_columns; })} />
      <Shell path={`${p}.on`} label="¿Con qué columnas se reconocen las filas?" required prefix group
        hint="Elegí una columna de cada lado. Que dos columnas se llamen parecido no prueba que signifiquen lo mismo: confirmalo con el sector. PENDIENTE_VALIDACIÓN_FUNCIONAL">
        {() => (
          <>
            {s.on.length === 0 && <p className="hint" data-testid="keys-empty">Todavía no elegiste ninguna clave.</p>}
            {s.on.map((k, i) => {
              const l = keyLeft(k); const r = keyRight(k); const cmp = keyCompare(k);
              const lt = typeOf(lc, l);
              const textOnly = lt === 'string' && typeOf(rc, r) === 'string';
              const open = cmpOpen.includes(i) || !!cmp?.length;
              const canInclude = typeof k !== 'string' && r !== '' && r !== l && !lc.some((c) => c.name === r);
              return (
                <fieldset className="field key-pair" key={i} data-testid={`key-${ix}-${i}`}>
                  <legend>Clave {i + 1}</legend>
                  <SelectField path={`${p}.on.${i}.left`} label={`Columna en ${a}`} required value={l || undefined} options={withTypes(lc)}
                    onChange={(v) => {
                      const keepR = v && r && typeOf(rc, r) === typeOf(lc, v) ? r : '';
                      setKey(i, v ?? '', keepR, cmp);
                    }} />
                  <SelectField path={`${p}.on.${i}.right`} label={`Columna en ${b}`} required value={r || undefined}
                    options={withTypes(rc, lt)} onChange={(v) => setKey(i, l, v ?? '', cmp)}
                    hint={lt ? `Solo se ofrecen columnas del mismo tipo (${TYPE_NAME[lt]}).` : 'Elegí primero la columna de la izquierda para ver solo las compatibles.'} />
                  {textOnly ? (
                    <>
                      <button type="button" className="btn small" aria-expanded={open} onClick={() => setCmpOpen((c) => (c.includes(i) ? c.filter((x) => x !== i) : [...c, i]))}>
                        Limpiar las claves del cruce…<span className="visually-hidden"> (clave {i + 1})</span>
                      </button>
                      {open && (
                        <>
                          <CleaningEditor legend={`Limpiezas de la clave ${i + 1}`} value={cmp} path={`${p}.on.${i}.compare`} maxRules={10}
                            hint={keyAppliesToResult(k)
                              ? 'Se limpian ambas claves para encontrar coincidencias. Los valores limpios también se usan en el resultado del cruce y en los pasos siguientes.'
                              : 'La limpieza se usa para encontrar coincidencias. Para ver los valores limpios en el reporte, marcá «Aplicar también la limpieza al resultado».'}
                            onChange={(v) => setKey(i, l, r, v)} />
                          {!!cmp?.length && <CheckField path={`${p}.on.${i}.apply_to_result`} label="Aplicar también la limpieza al resultado" checked={keyAppliesToResult(k)}
                            hint="Si lo desmarcás, solo se limpian las claves para comparar y el reporte conserva los valores originales."
                            onChange={(on) => setKey(i, l, r, cmp, on)} />}
                        </>
                      )}
                    </>
                  ) : <p className="hint">Limpiar para comparar solo está disponible entre columnas de texto.</p>}
                  {canInclude && (
                    <CheckField label={`Incluir también «${colLabel(rc, r)}» de ${b} en el resultado`} checked={includedKeys.includes(r)}
                      onChange={(on) => set((x) => {
                        const base = x.right_columns ?? nonKey.map((c) => c.name);
                        const nextCols = on ? [...base, r] : base.filter((n) => n !== r);
                        const plain = nextCols.filter((n) => nonKey.some((c) => c.name === n));
                        if (plain.length === nonKey.length && nextCols.length === plain.length) delete x.right_columns; else x.right_columns = nextCols;
                      })} />
                  )}
                  <button type="button" className="btn small" aria-label={`Quitar la clave ${i + 1}`} onClick={() => set((x) => { x.on.splice(i, 1); setCmpOpen([]); })}>Quitar clave</button>
                </fieldset>
              );
            })}
            <button type="button" className="btn small" disabled={s.on.length >= MAX_KEYS || !s.left || !s.right} data-testid={`add-key-${ix}`}
              onClick={() => set((x) => { x.on.push({ left: '', right: '' }); })}>
              Agregar otra clave{s.on.length >= MAX_KEYS ? ' (máximo 5)' : ''}
            </button>
            {sameName.length > 0 && (
              <fieldset className="field">
                <legend>Atajo: columnas que se llaman igual en ambos archivos</legend>
                <div className="checklist">
                  {sameName.map((c) => (
                    <label key={c.name} className="check">
                      <input type="checkbox" checked={s.on.some((k) => isSameNameKey(k, c.name))} disabled={readOnly}
                        onChange={(e) => toggleSame(c.name, e.target.checked)} /> {c.label}
                    </label>
                  ))}
                </div>
              </fieldset>
            )}
          </>
        )}
      </Shell>
      <RadioGroup path={`${p}.how`} required legend={`¿Qué hacer con las filas de «${a}» que no encuentran pareja en «${b}»?`} value={s.how}
        onHelp={() => setHelp('how')}
        options={[
          { value: 'left', label: `Conservar todas las filas de ${a} aunque no encuentren pareja en ${b}` },
          { value: 'inner', label: 'Conservar solo las filas que coinciden' },
        ]}
        onChange={(v) => set((x) => { x.how = v as 'left' | 'inner'; })} />
      <RadioGroup path={`${p}.cardinality`} required legend={`¿Cuántas filas de «${b}» puede tener cada fila de «${a}»?`} value={s.cardinality}
        onHelp={() => setHelp('cardinality')}
        options={[
          { value: 'N:1', label: `Cada fila de ${a} debe encontrar como máximo una fila en ${b}` },
          { value: '1:1', label: `Cada fila de ${a} encuentra una sola fila en ${b} y viceversa` },
          { value: '1:N', label: `Cada fila de ${a} puede encontrar varias filas en ${b}` },
        ]}
        onChange={(v) => set((x) => { x.cardinality = v as JoinDef['cardinality']; })} />
      <RadioGroup path={`${p}.on_unmatched`} required legend={`¿Qué hacer cuando una fila de «${a}» no encuentra pareja?`} value={s.on_unmatched}
        onHelp={() => setHelp('unmatched')}
        options={[
          { value: 'report', label: 'Avisar y seguir: queda en «Inconsistencias»' },
          { value: 'error', label: 'Frenar el proceso: el operador no puede procesar' },
        ]}
        onChange={(v) => set((x) => { x.on_unmatched = v as 'report' | 'error'; })} />
      <RadioGroup path={`${p}.on_duplicate_key`} required legend={`¿Qué hacer si la columna en común está repetida en «${b}»?`} value={s.on_duplicate_key}
        onHelp={() => setHelp('duplicate')}
        options={[
          { value: 'report', label: 'Avisar y seguir: queda en «Inconsistencias» (no se usan esas filas para completar)' },
          { value: 'error', label: 'Frenar el proceso' },
        ]}
        onChange={(v) => set((x) => { x.on_duplicate_key = v as 'report' | 'error'; })} />
      {nonKey.length > 0 && (
        <CheckList path={`${p}.right_columns`} legend={`Columnas de «${b}» que se agregan al resultado`}
          options={colOpts(nonKey)} selected={sel}
          onChange={(v) => set((x) => {
            const inc = (x.right_columns ?? []).filter((n) => keyNames.has(n));
            if (v.length === nonKey.length && inc.length === 0) delete x.right_columns; else x.right_columns = [...v, ...inc];
          })} />
      )}
      <CheckField label="Informar este cruce al operador en el resultado" checked={isReported(def, s.id)} testId={`report-${ix}`}
        hint={`El operador va a ver “${stepName(s)}: X emparejadas, Y sin coincidencia”. Usá un nombre que él entienda.`}
        onChange={(on) => change((d) => setReported(d, s.id, on))} />
      {s.left && s.right && s.on.length > 0 && s.on.every((k) => keyLeft(k) && keyRight(k)) && s.how && s.on_unmatched && s.on_duplicate_key && (
        <p className="summary-nl" data-testid={`join-summary-${ix}`}>
          Por cada fila de {a} buscamos la fila de {b} con {s.on.map((k) => (keyLeft(k) === keyRight(k) ? `el mismo ${colLabel(lc, keyLeft(k))}` : `${colLabel(rc, keyRight(k))} igual a ${colLabel(lc, keyLeft(k))}`)).join(' y ')}{s.on.some((k) => keyCompare(k)?.length) ? ' (comparando valores limpios)' : ''}.{' '}
          {s.on.filter((k) => keyAppliesToResult(k)).map((k) => `La clave «${colLabel(lc, keyLeft(k))}» queda limpia también en el resultado. `).join('')}
          {s.how === 'left' ? 'Si no la encontramos, la fila se conserva' : 'Si no la encontramos, la fila no queda en el resultado'}
          {s.on_unmatched === 'report' ? ' y se informa en Inconsistencias.' : ', y se frena el proceso.'}{' '}
          {s.on_duplicate_key === 'report' ? `Si ${b} tiene el dato repetido, se avisa y se sigue.` : `Si ${b} tiene el dato repetido, se frena el proceso.`}
        </p>
      )}
      {help && (
        <Dialog title="¿Qué significa?" onClose={() => setHelp(null)}>
          <HelpExample topic={help} a={a} b={b} value={helpValue} />
          <div className="actions"><button type="button" className="btn primary" onClick={() => setHelp(null)}>Entendido</button></div>
        </Dialog>
      )}
    </div>
  );
}

// ---------- Apilar ----------
export function UnionForm({ ix }: { ix: number }) {
  const { step: s, set, datasets, def, p } = useStep<UnionDef>(ix);
  const remaining = datasets.filter((o) => !s.inputs.includes(o.value));
  const move = (i: number, d: -1 | 1) => set((x) => { [x.inputs[i], x.inputs[i + d]] = [x.inputs[i + d]!, x.inputs[i]!]; });
  return (
    <div className="step-form">
      <NameField ix={ix} />
      <p className="hint">Los archivos o resultados que apilás tienen que tener exactamente las mismas columnas y los mismos tipos. El orden de las filas será el de esta lista.</p>
      <ol data-testid={`union-list-${ix}`}>
        {s.inputs.map((id, i) => (
          <li key={id}>{datasetLabel(def, id)}{' '}
            <ItemButtons name={datasetLabel(def, id)} index={i} total={s.inputs.length} onUp={() => move(i, -1)} onDown={() => move(i, 1)}
              onRemove={() => set((x) => { x.inputs.splice(i, 1); })} />
          </li>
        ))}
      </ol>
      <SelectField path={`${p}.inputs`} label="Agregar a la lista" required value={undefined} options={remaining} placeholder="Elegí una fuente o un resultado"
        onChange={(v) => { if (v) set((x) => { x.inputs.push(v); }); }} />
      <CheckField label="Agregar una columna con el origen de cada fila" checked={s.source_column !== undefined}
        onChange={(on) => set((x) => { if (on) x.source_column = 'origen'; else delete x.source_column; })} />
      {s.source_column !== undefined && (
        <TextField path={`${p}.source_column`} label="Nombre de la columna" value={s.source_column} onChange={(v) => set((x) => { x.source_column = v; })}
          onBlur={() => set((x) => { x.source_column = slugId(x.source_column ?? '', 63) || 'origen'; })} />
      )}
    </div>
  );
}

// ---------- Filtrar ----------
const COND_OPS: { value: ConditionOp; label: string }[] = [
  { value: 'eq', label: 'es igual a' }, { value: 'ne', label: 'no es igual a' }, { value: 'gt', label: 'es mayor que' },
  { value: 'gte', label: 'es mayor o igual que' }, { value: 'lt', label: 'es menor que' }, { value: 'lte', label: 'es menor o igual que' },
  { value: 'in', label: 'está en la lista' }, { value: 'not_null', label: 'no está vacía' }, { value: 'is_null', label: 'está vacía' },
];
const CMP_OPS: ConditionOp[] = ['eq', 'ne', 'gt', 'gte', 'lt', 'lte'];
const coerce = (v: string, type?: string): string | number => (type === 'integer' && /^-?\d+$/.test(v.trim()) ? Number(v) : v);

export function FilterForm({ ix }: { ix: number }) {
  const { step: s, set, cols, datasets, p } = useStep<FilterDef>(ix);
  const cs = cols(s.input);
  const setCond = (i: number, fn: (c: ConditionDef) => void) => set((x) => fn(x.conditions[i]!));
  return (
    <div className="step-form">
      <NameField ix={ix} />
      <SelectField path={`${p}.input`} label="Qué usa como entrada" required value={s.input} options={datasets} onChange={(v) => set((x) => { x.input = v; })} />
      <RadioGroup path={`${p}.match`} required legend="¿Qué filas se conservan?" value={s.match}
        options={[{ value: 'all', label: 'Las que cumplen todas las condiciones' }, { value: 'any', label: 'Las que cumplen alguna de las condiciones' }]}
        onChange={(v) => set((x) => { x.match = v as 'all' | 'any'; })} />
      {s.conditions.map((c, i) => {
        const type = cs.find((k) => k.name === c.column)?.type;
        const noVal = c.op === 'not_null' || c.op === 'is_null';
        return (
          <div className="cond" key={i} data-testid={`cond-${ix}-${i}`}>
            <SelectField path={`${p}.conditions.${i}.column`} label={`Columna de la condición ${i + 1}`} required value={c.column} options={colOpts(cs)}
              onChange={(v) => setCond(i, (x) => { x.column = v; })} />
            <SelectField path={`${p}.conditions.${i}.op`} label="Condición" required value={c.op} options={COND_OPS}
              onChange={(v) => setCond(i, (x) => {
                x.op = v as ConditionOp | undefined; delete x.value; delete x.values;
                if (!v || !CMP_OPS.includes(v as ConditionOp)) delete x.value_column;
              })} />
            {c.op && CMP_OPS.includes(c.op) && (
              <RadioGroup path={`${p}.conditions.${i}.compare_with`} legend={`Comparar la condición ${i + 1} con`} value={c.value_column !== undefined ? 'column' : 'value'}
                options={[{ value: 'value', label: 'Un valor fijo' }, { value: 'column', label: 'Otra columna' }]}
                onChange={(v) => setCond(i, (x) => { delete x.value; delete x.values; if (v === 'column') x.value_column = ''; else delete x.value_column; })} />
            )}
            {c.op && CMP_OPS.includes(c.op) && c.value_column !== undefined && (
              <SelectField path={`${p}.conditions.${i}.value_column`} label={`Otra columna de la condición ${i + 1}`} required value={c.value_column || undefined}
                options={colOpts(cs.filter((k) => k.name !== c.column && (!type || !k.type || k.type === type)))}
                hint="Tiene que ser del mismo tipo que la columna elegida."
                onChange={(v) => setCond(i, (x) => { x.value_column = v ?? ''; })} />
            )}
            {!noVal && c.op && c.value_column === undefined && (
              <TextField path={`${p}.conditions.${i}.${c.op === 'in' ? 'values' : 'value'}`} label={c.op === 'in' ? 'Valores (separados por coma)' : 'Valor'} required
                value={c.op === 'in' ? (c.values ?? []).join(', ') : c.value === undefined ? '' : String(c.value)}
                onChange={(v) => setCond(i, (x) => {
                  if (c.op === 'in') { x.values = v.split(',').map((t) => t.trim()).filter(Boolean).map((t) => coerce(t, type)); if (!x.values.length) delete x.values; }
                  else if (v === '') delete x.value; else x.value = coerce(v, type);
                })} />
            )}
            <button type="button" className="btn small" onClick={() => set((x) => { x.conditions.splice(i, 1); })}>Quitar condición {i + 1}</button>
          </div>
        );
      })}
      <button type="button" className="btn small" onClick={() => set((x) => { x.conditions.push({}); })}>Agregar condición</button>
      <TextField path={`${p}.reason`} label="Motivo del filtro" required maxLength={200} value={s.reason}
        hint="Se informa en «Inconsistencias» para cada fila que queda afuera." onChange={(v) => set((x) => { x.reason = v; })} />
    </div>
  );
}

// ---------- Quitar duplicados ----------
export function DedupForm({ ix }: { ix: number }) {
  const { step: s, set, cols, datasets, p } = useStep<DedupDef>(ix);
  return (
    <div className="step-form">
      <NameField ix={ix} />
      <SelectField path={`${p}.input`} label="Qué usa como entrada" required value={s.input} options={datasets} onChange={(v) => set((x) => { x.input = v; x.keys = []; })} />
      <CheckList path={`${p}.keys`} legend="Una fila está repetida si coinciden estas columnas" required options={colOpts(cols(s.input))} selected={s.keys}
        onChange={(v) => set((x) => { x.keys = v; })} />
      <RadioGroup path={`${p}.keep`} required legend="¿Qué fila se conserva de cada grupo repetido?" value={s.keep}
        options={[
          { value: 'first', label: 'La primera que aparece en el archivo' },
          { value: 'none', label: 'Ninguna: se quitan todas las filas repetidas' },
        ]}
        onChange={(v) => set((x) => { x.keep = v as 'first' | 'none'; })} />
      <RadioGroup path={`${p}.report`} required legend="¿Cómo se informan las filas descartadas?" value={s.report}
        hint="Siempre quedan en «Inconsistencias»; esto define si además cuentan como advertencia."
        options={[{ value: 'warning', label: 'Como advertencia (el proceso termina con observaciones)' }, { value: 'info', label: 'Solo como información' }]}
        onChange={(v) => set((x) => { x.report = v as 'warning' | 'info'; })} />
    </div>
  );
}

// ---------- Resumir ----------
const FNS = [
  { value: 'sum', label: 'Sumar' }, { value: 'count', label: 'Contar filas' }, { value: 'mean', label: 'Promedio' },
  { value: 'min', label: 'Mínimo' }, { value: 'max', label: 'Máximo' },
];
export function AggregateForm({ ix }: { ix: number }) {
  const { step: s, set, cols, datasets, p } = useStep<AggregateDef>(ix);
  const cs = cols(s.input);
  return (
    <div className="step-form">
      <NameField ix={ix} />
      <SelectField path={`${p}.input`} label="Qué usa como entrada" required value={s.input} options={datasets} onChange={(v) => set((x) => { x.input = v; x.group_by = []; })} />
      <CheckList path={`${p}.group_by`} legend="Agrupar por (como las filas de una tabla dinámica)" options={colOpts(cs)} selected={s.group_by}
        onChange={(v) => set((x) => { x.group_by = v; })} />
      {s.measures.map((m, i) => {
        const numeric = m.fn === 'sum' || m.fn === 'mean';
        const fieldOpts = colOpts(numeric ? cs.filter((c) => c.type === 'integer' || c.type === 'decimal') : cs);
        return (
          <div className="cond" key={i} data-testid={`measure-${ix}-${i}`}>
            <SelectField path={`${p}.measures.${i}.fn`} label={`Cálculo de la medición ${i + 1}`} required value={m.fn} options={FNS}
              onChange={(v) => set((x) => { const t = x.measures[i]!; t.fn = v as typeof m.fn; if (v === 'count') delete t.field; if (v !== 'mean') delete t.scale; })} />
            {m.fn && m.fn !== 'count' && (
              <SelectField path={`${p}.measures.${i}.field`} label="Columna" required value={m.field} options={fieldOpts} onChange={(v) => set((x) => { x.measures[i]!.field = v; })} />
            )}
            <TextField path={`${p}.measures.${i}.as`} label="Nombre de la columna resultante" required value={m.as}
              hint="Sin tildes ni espacios (por ejemplo: importe_total)." onChange={(v) => set((x) => { x.measures[i]!.as = v; })}
              onBlur={() => set((x) => { const t = x.measures[i]!; t.as = slugId(t.as, 63); })} />
            {m.fn === 'mean' && (
              <NumberField path={`${p}.measures.${i}.scale`} label="Decimales del promedio" required min={0} max={10} value={m.scale}
                onChange={(v) => set((x) => { x.measures[i]!.scale = v; })} />
            )}
            <button type="button" className="btn small" onClick={() => set((x) => { x.measures.splice(i, 1); })}>Quitar medición {i + 1}</button>
          </div>
        );
      })}
      <button type="button" className="btn small" onClick={() => set((x) => { x.measures.push({ as: '' }); })}>Agregar medición</button>
    </div>
  );
}

// ---------- Calcular (árbol simple: una cuenta entre dos operandos + redondeo opcional) ----------
type Kind = 'column' | 'value';
interface Simple { op?: 'add' | 'sub' | 'mul' | 'div'; a: { kind: Kind; v: string }; b: { kind: Kind; v: string }; round: boolean; decimals?: number }
const OPS = [{ value: 'add', label: 'Sumar' }, { value: 'sub', label: 'Restar' }, { value: 'mul', label: 'Multiplicar' }, { value: 'div', label: 'Dividir' }];

function operandOf(o: Operand | undefined): { kind: Kind; v: string } | null {
  if (!o) return { kind: 'column', v: '' };
  if ('column' in o) return { kind: 'column', v: o.column };
  if ('value' in o) return { kind: 'value', v: o.value };
  return null;
}
export function parseSimple(e: Expr | undefined): Simple | null | 'empty' {
  if (!e) return 'empty';
  let round = false; let decimals: number | undefined; let bin: Expr = e;
  if (e.op === 'round') {
    round = true; decimals = e.decimals;
    const inner = e.args[0];
    if (!inner || !('op' in inner) || inner.op === 'round') return null;
    bin = inner;
  }
  if (bin.op === 'round') return null;
  const a = operandOf(bin.args[0]); const b = operandOf(bin.args[1]);
  if (!a || !b) return null;
  return { op: bin.op, a, b, round, decimals };
}
const toOperand = (o: { kind: Kind; v: string }): Operand | null => (o.v === '' ? null : o.kind === 'column' ? { column: o.v } : { value: o.v });
export function buildExpr(s: Simple): Expr | undefined {
  const a = toOperand(s.a); const b = toOperand(s.b);
  if (!s.op || !a || !b) return undefined;
  const bin: Expr = { op: s.op, args: [a, b] };
  if (!s.round) return bin;
  if (s.decimals === undefined) return undefined;
  return { op: 'round', decimals: s.decimals, args: [bin] };
}

export function CalculateForm({ ix }: { ix: number }) {
  const { step: s, set, cols, datasets, p } = useStep<CalculateDef>(ix);
  const parsed = parseSimple(s.expr);
  const [local, setLocal] = useState<Simple>(() => (parsed && parsed !== 'empty' ? parsed : { a: { kind: 'column', v: '' }, b: { kind: 'column', v: '' }, round: false }));
  // Si el paso cambia desde afuera (reordenar, JSON), el armado local se vuelve a leer.
  useEffect(() => {
    const cur = JSON.stringify(buildExpr(local) ?? null);
    if (s.expr && JSON.stringify(s.expr) !== cur) {
      const pr = parseSimple(s.expr);
      if (pr && pr !== 'empty') setLocal(pr);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [s.expr]);
  const numeric = colOpts(cols(s.input).filter((c) => c.type === 'integer' || c.type === 'decimal'));
  const upd = (fn: (l: Simple) => void) => {
    const n = JSON.parse(JSON.stringify(local)) as Simple;
    fn(n);
    setLocal(n);
    const e = buildExpr(n);
    set((x) => { if (e) x.expr = e; else delete x.expr; });
  };
  function operand(which: 'a' | 'b', title: string) {
    const o = local[which];
    return (
      <div className="cond">
        <SelectField path={`${p}.expr.${which}`} label={`${title}: tipo`} value={o.kind} placeholder="Elegí una opción"
          options={[{ value: 'column', label: 'Una columna' }, { value: 'value', label: 'Un valor fijo' }]}
          onChange={(v) => upd((l) => { l[which] = { kind: (v as Kind) ?? 'column', v: '' }; })} />
        {o.kind === 'column'
          ? <>
            <SelectField path={`${p}.expr.${which}.c`} label={`${title}: columna`} value={o.v || undefined} options={numeric} onChange={(v) => upd((l) => { l[which].v = v ?? ''; })} />
            {numeric.length === 0 && (
              <p className="hint" data-testid={`calc-no-numeric-${ix}-${which}`}>
                {s.input
                  ? 'No hay columnas numéricas para elegir. Solo se pueden usar columnas de tipo «Número entero» o «Importe / decimal»: revisá el tipo de cada columna en el paso Fuentes.'
                  : 'Primero elegí qué usa como entrada.'}
              </p>
            )}
          </>
          : <TextField path={`${p}.expr.${which}.v`} label={`${title}: valor`} value={o.v} hint="Número con punto decimal, por ejemplo 1.21" onChange={(v) => upd((l) => { l[which].v = v; })} />}
      </div>
    );
  }
  return (
    <div className="step-form">
      <NameField ix={ix} />
      <SelectField path={`${p}.input`} label="Qué usa como entrada" required value={s.input} options={datasets} onChange={(v) => set((x) => { x.input = v; })} />
      <TextField path={`${p}.column`} label="Nombre de la columna nueva" required value={s.column} hint="Sin tildes ni espacios (por ejemplo: importe_promedio)."
        onChange={(v) => set((x) => { x.column = v; })} onBlur={() => set((x) => { x.column = slugId(x.column, 63); })} />
      <RadioGroup path={`${p}.type`} required legend="El resultado es" value={s.type}
        options={[{ value: 'decimal', label: 'Un importe / decimal' }, { value: 'integer', label: 'Un número entero' }]}
        onChange={(v) => set((x) => { x.type = v as 'decimal' | 'integer'; if (v === 'integer') delete x.scale; })} />
      {s.type === 'decimal' && (
        <NumberField path={`${p}.scale`} label="Decimales del resultado" required min={0} max={10} value={s.scale} onChange={(v) => set((x) => { x.scale = v; })} />
      )}
      {parsed === null ? (
        <p className="hint" data-testid={`calc-complex-${ix}`}>Este cálculo es más complejo de lo que se puede editar acá. Editalo en la Vista avanzada (JSON).</p>
      ) : (
        <>
          {operand('a', 'Primer dato')}
          <SelectField path={`${p}.expr.op`} label="Operación" required value={local.op} options={OPS} onChange={(v) => upd((l) => { l.op = v as Simple['op']; })} />
          {operand('b', 'Segundo dato')}
          <CheckField label="Redondear el resultado" checked={local.round} onChange={(on) => upd((l) => { l.round = on; if (!on) delete l.decimals; })} />
          {local.round && (
            <NumberField path={`${p}.expr.decimals`} label="Decimales del redondeo" required min={0} max={10} value={local.decimals}
              hint="Se usa la política de redondeo elegida en Datos generales." onChange={(v) => upd((l) => { l.decimals = v; })} />
          )}
        </>
      )}
    </div>
  );
}

// ---------- Limpiar valores ----------
export function NormalizeForm({ ix }: { ix: number }) {
  const { step: s, set, cols, datasets, p } = useStep<NormalizeDef>(ix);
  const cs = cols(s.input).filter((c) => c.type === 'string');
  const chosen = Object.keys(s.columns ?? {});
  const lists = chosen.map((c) => JSON.stringify(s.columns[c]));
  const [separate, setSeparate] = useState(() => !lists.every((l) => l === lists[0]));
  const shared = !separate && lists.every((l) => l === lists[0]);
  const hasInto = !!s.into && Object.keys(s.into).length > 0;
  const allNames = () => cols(s.input).map((c) => c.name);
  const suggest = (x: NormalizeDef, col: string) => uniqueName(`${col}_limpia`.slice(0, 63), [...allNames(), ...Object.values(x.into ?? {})], 63);
  return (
    <div className="step-form">
      <NameField ix={ix} />
      <SelectField path={`${p}.input`} label="Qué usa como entrada" required value={s.input} options={datasets}
        onChange={(v) => set((x) => { x.input = v; x.columns = {}; delete x.into; })} />
      <p className="hint">Sirve para limpiar valores antes o después de un cruce. No elimina filas.</p>
      <CheckList path={`${p}.columns`} legend="Columnas de texto a limpiar" required options={colOpts(cs)} selected={chosen}
        hint="Solo se ofrecen columnas de texto."
        onChange={(v) => set((x) => {
          const first = Object.values(x.columns ?? {})[0] ?? [];
          const next: Record<string, Normalizer[]> = {};
          for (const c of v) next[c] = x.columns?.[c] ?? JSON.parse(JSON.stringify(first));
          x.columns = next;
          if (x.into) {
            const ni: Record<string, string> = {};
            for (const c of v) ni[c] = x.into[c] ?? suggest(x, c);
            x.into = ni;
          }
        })} />
      {chosen.length > 1 && (
        <CheckField label="Usar las mismas limpiezas para todas las columnas" checked={!separate} testId={`same-cleaning-${ix}`}
          hint="Si lo desmarcás, cada columna tiene su propia lista de limpiezas."
          onChange={(on) => {
            if (on) set((x) => { const f = x.columns[chosen[0] as string] ?? []; for (const c of Object.keys(x.columns)) x.columns[c] = JSON.parse(JSON.stringify(f)); });
            setSeparate(!on);
          }} />
      )}
      {chosen.length > 0 && shared && (
        <CleaningEditor legend="Limpiezas (se aplican a todas las columnas elegidas)" value={s.columns[chosen[0] as string]} path={`${p}.columns.${chosen[0]}`}
          onChange={(v) => set((x) => { for (const c of Object.keys(x.columns)) x.columns[c] = v ? JSON.parse(JSON.stringify(v)) : []; })} />
      )}
      {chosen.length > 0 && !shared && chosen.map((c) => (
        <CleaningEditor key={c} legend={`Limpiezas de «${cs.find((k) => k.name === c)?.label ?? c}»`} value={s.columns[c]} path={`${p}.columns.${c}`}
          onChange={(v) => set((x) => { x.columns[c] = v ?? []; })} />
      ))}
      {chosen.length > 0 && (
        <CheckField label="Guardar en una columna nueva y conservar la original" checked={hasInto} testId={`into-${ix}`}
          hint="Si lo dejás sin marcar, la columna se reemplaza por el valor limpio."
          onChange={(on) => set((x) => {
            if (!on) { delete x.into; return; }
            const ni: Record<string, string> = {};
            for (const c of Object.keys(x.columns)) ni[c] = suggest({ ...x, into: ni }, c);
            x.into = ni;
          })} />
      )}
      {hasInto && chosen.map((c) => (
        <TextField key={c} path={`${p}.into.${c}`} label={`Nombre de la columna nueva para «${cs.find((k) => k.name === c)?.label ?? c}»`} value={s.into?.[c]} maxLength={63}
          hint="Minúsculas, números y guion bajo." onChange={(v) => set((x) => { x.into = { ...(x.into ?? {}), [c]: v }; })}
          onBlur={() => set((x) => { if (x.into?.[c]) x.into[c] = slugId(x.into[c], 63) || x.into[c]; })} />
      ))}
    </div>
  );
}

// ---------- Agregar columna fija ----------
const TYPE_OPTS: Opt[] = [
  { value: 'string', label: 'Texto' }, { value: 'integer', label: 'Número entero' },
  { value: 'decimal', label: 'Importe / decimal' }, { value: 'date', label: 'Fecha' },
];
/** Texto → valor tipado del contrato: entero como número, el resto como texto. */
const typedValue = (v: string, type?: string): string | number => (type === 'integer' && /^-?\d+$/.test(v.trim()) ? Number(v) : v);
const valueHint = (t?: string) => (t === 'date' ? 'Formato AAAA-MM-DD, por ejemplo 2026-12-31.' : t === 'decimal' ? 'Número con punto decimal, por ejemplo 123.45.' : t === 'integer' ? 'Número entero, por ejemplo 1.' : undefined);

export function ConstantForm({ ix }: { ix: number }) {
  const { step: s, set, datasets, p } = useStep<ConstantDef>(ix);
  return (
    <div className="step-form">
      <NameField ix={ix} />
      <SelectField path={`${p}.input`} label="Qué usa como entrada" required value={s.input} options={datasets} onChange={(v) => set((x) => { x.input = v; })} />
      <TextField path={`${p}.column`} label="Nombre de la columna nueva" required value={s.column} hint="Sin tildes ni espacios (por ejemplo: canal_fijo)."
        onChange={(v) => set((x) => { x.column = v; })} onBlur={() => set((x) => { x.column = slugId(x.column, 63); })} />
      <RadioGroup path={`${p}.type`} required legend="La columna es de tipo" value={s.type} options={TYPE_OPTS as { value: string; label: string }[]}
        onChange={(v) => set((x) => { x.type = v as ColType; delete x.value; if (v !== 'decimal') delete x.scale; })} />
      {s.type === 'decimal' && (
        <NumberField path={`${p}.scale`} label="Decimales" required min={0} max={10} value={s.scale} onChange={(v) => set((x) => { x.scale = v; })} />
      )}
      <TextField path={`${p}.value`} label="Valor (igual en todas las filas)" required value={s.value === undefined ? '' : String(s.value)} hint={valueHint(s.type)}
        onChange={(v) => set((x) => { if (v === '') delete x.value; else x.value = typedValue(v, x.type); })} />
    </div>
  );
}

// ---------- Completar vacíos ----------
export function FillNullForm({ ix }: { ix: number }) {
  const { step: s, set, cols, datasets, p } = useStep<FillNullDef>(ix);
  const cs = cols(s.input);
  const chosen = Object.keys(s.values ?? {});
  return (
    <div className="step-form">
      <NameField ix={ix} />
      <SelectField path={`${p}.input`} label="Qué usa como entrada" required value={s.input} options={datasets} onChange={(v) => set((x) => { x.input = v; x.values = {}; })} />
      <CheckList path={`${p}.values`} legend="Columnas cuyos vacíos se completan" required options={colOpts(cs)} selected={chosen}
        onChange={(v) => set((x) => {
          const next: Record<string, string | number> = {};
          for (const k of v) next[k] = x.values[k] ?? (cs.find((c) => c.name === k)?.type === 'integer' ? 0 : '');
          x.values = next;
        })} />
      {chosen.map((k) => {
        const info = cs.find((c) => c.name === k);
        const v = s.values[k];
        return (
          <TextField key={k} path={`${p}.values.${k}`} label={`Valor para los vacíos de «${info?.label ?? k}»`} required value={v === undefined ? '' : String(v)}
            hint={valueHint(info?.type)} onChange={(t) => set((x) => { x.values[k] = typedValue(t, info?.type); })} />
        );
      })}
      <p className="hint">Un vacío completado ya no se informa como faltante: usalo solo cuando el sector confirmó que corresponde.</p>
    </div>
  );
}
