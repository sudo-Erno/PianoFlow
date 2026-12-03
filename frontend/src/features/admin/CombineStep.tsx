import { useEffect, useLayoutEffect, useState } from 'react';
import type { StepDef } from '../../api/recipeDefinition';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { ItemButtons, SelectField, useEditorCtx } from './fields';
import { AggregateForm, CalculateForm, ConstantForm, FillNullForm, DedupForm, FilterForm, JoinForm, NormalizeForm, UnionForm } from './StepForms';
import { datasetLabel, newId, orderError, stepName, STEP_TYPE_LABEL, stepOfPath, stepRefs } from './model';

const NEW_STEPS: { op: 'union' | 'join' | 'filter' | 'deduplicate' | 'aggregate' | 'calculate' | 'normalize' | 'constant' | 'fill_null'; title: string; help: string }[] = [
  { op: 'union', title: 'Apilar', help: 'Juntar archivos o resultados con las mismas columnas, uno debajo del otro.' },
  { op: 'join', title: 'Cruzar', help: 'Buscar en un archivo los datos de otro, como un BUSCARV, usando una o más columnas en común.' },
  { op: 'filter', title: 'Filtrar', help: 'Quedarse solo con las filas que cumplen una condición.' },
  { op: 'deduplicate', title: 'Quitar duplicados', help: 'Eliminar filas repetidas según las columnas que elijas.' },
  { op: 'aggregate', title: 'Resumir', help: 'Agrupar y sumar, contar o promediar, como una tabla dinámica.' },
  { op: 'calculate', title: 'Calcular', help: 'Crear una columna nueva con una cuenta entre columnas.' },
  { op: 'normalize', title: 'Limpiar valores', help: 'Ordenar el texto de una o más columnas (quitar guiones, espacios, ceros…), antes o después de cruzar.' },
  { op: 'constant', title: 'Agregar columna fija', help: 'Sumar una columna con el mismo valor en todas las filas (por ejemplo, un texto o un 1).' },
  { op: 'fill_null', title: 'Completar vacíos', help: 'Reemplazar las celdas vacías de una o más columnas por un valor, por ejemplo 0.' },
];

function blank(op: (typeof NEW_STEPS)[number]['op'], id: string): StepDef {
  switch (op) {
    case 'union': return { id, op, inputs: [] };
    case 'join': return { id, op, on: [] };
    case 'filter': return { id, op, conditions: [{}] };
    case 'deduplicate': return { id, op, keys: [] };
    case 'aggregate': return { id, op, group_by: [], measures: [{ as: '' }] };
    case 'normalize': return { id, op, columns: {} };
    case 'fill_null': return { id, op, values: {} };
    default: return { id, op, column: '' };
  }
}

function FlowList() {
  const { def } = useEditorCtx();
  return (
    <section aria-labelledby="flow-title" data-testid="flow">
      <h3 id="flow-title">Flujo de la receta</h3>
      <ol className="flow">
        <li>Fuentes: {def.inputs.length ? def.inputs.map((i) => i.label || 'sin nombre').join(', ') : 'ninguna todavía'}.</li>
        {def.steps.map((s, i) => {
          const refs = stepRefs(s);
          return (
            <li key={s.id}>Paso {i + 1}: {stepName(s)} ({STEP_TYPE_LABEL[s.op]}). Entradas: {refs.length ? refs.map((r) => datasetLabel(def, r)).join(' + ') : 'sin elegir'}.</li>
          );
        })}
        <li>Resultado: {def.outputs.sheets.length ? `reporte con ${def.outputs.sheets.length} ${def.outputs.sheets.length === 1 ? 'hoja' : 'hojas'} más «Inconsistencias».` : 'todavía sin hojas.'}</li>
      </ol>
      {def.steps.length > 0 && (
        <p className="flow-line" aria-hidden="true">
          {def.steps.map((s, i) => `${stepRefs(s).map((r) => datasetLabel(def, r)).join(' + ') || '…'} → (${i + 1}) ${stepName(s)}`).join('   ·   ')}
        </p>
      )}
    </section>
  );
}

export function CombineStep() {
  const { def, change, errors, announce, visible, focusRequest } = useEditorCtx();
  const [open, setOpen] = useState<number | null>(null);
  const [menu, setMenu] = useState(false);
  const [blocked, setBlocked] = useState<string | null>(null);
  const [ask, setAsk] = useState<number | null>(null);
  const [focusId, setFocusId] = useState<string | null>(null);
  useLayoutEffect(() => {
    const ix = focusRequest ? /^steps\.(\d+)(?:\.|$)/.exec(focusRequest.path)?.[1] : undefined;
    if (ix !== undefined) setOpen(Number(ix));
  }, [focusRequest]);
  useEffect(() => { if (focusId) { document.getElementById(focusId)?.focus(); setFocusId(null); } }, [focusId, def.steps]);

  function add(op: (typeof NEW_STEPS)[number]['op']) {
    change((d) => { d.steps.push(blank(op, newId(d, 'paso'))); });
    setOpen(def.steps.length);
    setMenu(false);
    announce('Paso agregado.');
  }
  function move(ix: number, dir: -1 | 1) {
    const next = [...def.steps];
    [next[ix], next[ix + dir]] = [next[ix + dir] as StepDef, next[ix] as StepDef];
    const err = orderError(next);
    if (err) { setBlocked(err); return; }
    setBlocked(null);
    const id = def.steps[ix]!.id;
    change((d) => { d.steps = next; });
    setFocusId(`stp-${id}-${dir < 0 ? 'up' : 'down'}`);
    announce(`“${stepName(next[ix + dir] as StepDef)}” ahora es el paso ${ix + dir + 1} de ${next.length}.`);
    if (open === ix) setOpen(ix + dir);
  }
  function remove(ix: number) {
    change((d) => {
      const id = d.steps[ix]!.id;
      d.steps.splice(ix, 1);
      if (d.summary.processed_input === id) delete d.summary.processed_input;
      if (d.summary.match_steps) { d.summary.match_steps = d.summary.match_steps.filter((x) => x !== id); if (!d.summary.match_steps.length) delete d.summary.match_steps; }
    });
    setAsk(null); setOpen(null);
    announce('Paso quitado.');
  }
  const dependents = (ix: number) => {
    const id = def.steps[ix]!.id;
    return def.steps.filter((s, k) => k !== ix && stepRefs(s).includes(id));
  };
  const partial = errors.some((e) => e.code !== 'LOCAL' && stepOfPath(e.path) !== 3);
  const msgs = (ix: number) => errors.filter((e) => (e.path.startsWith(`steps.${ix}.`) || e.path === `steps.${ix}`) && visible(e.path));
  const nErr = (ix: number) => errors.filter((e) => e.path.startsWith(`steps.${ix}.`) || e.path === `steps.${ix}`).length;

  const ds = [
    ...def.inputs.map((i) => ({ value: i.id, label: i.label || 'Fuente sin nombre', group: 'Fuentes' })),
    ...def.steps.map((s) => ({ value: s.id, label: stepName(s), group: 'Resultados de pasos' })),
  ];
  return (
    <>
      <FlowList />
      <h3>Pasos</h3>
      {blocked && <p role="alert" className="field-error" data-testid="move-blocked"><span aria-hidden="true">✖ </span>{blocked}</p>}
      {def.steps.length === 0 && (
        <p data-testid="steps-empty">Todavía no hay pasos. Agregá un paso para combinar las fuentes.</p>
      )}
      {partial && <p className="hint" data-testid="partial-note">La validación completa estará disponible cuando completes los pasos siguientes.</p>}
      <ol className="steps" data-testid="steps-list">
        {def.steps.map((s, ix) => {
          const refs = stepRefs(s);
          const n = nErr(ix);
          const known = ['union', 'join', 'filter', 'deduplicate', 'aggregate', 'calculate', 'normalize', 'constant', 'fill_null'].includes(s.op);
          return (
            <li key={ix} className="card step-card" data-testid={`step-${ix}`}>
              <div className="source-head">
                <p>
                  <strong>{ix + 1}. {STEP_TYPE_LABEL[s.op]} · «{stepName(s)}»</strong>{' '}
                  <span>{refs.map((r) => datasetLabel(def, r)).join(' + ')}</span>{' '}
                  {n > 0 ? <span className="badge tone-error">✖ {n} {n === 1 ? 'error' : 'errores'}</span> : partial ? <span className="badge tone-neutral">ℹ Revisión parcial</span> : <span className="badge tone-success">✔ Sin errores</span>}
                </p>
                <span className="row-actions">
                  <button type="button" className="btn small" aria-expanded={open === ix} onClick={() => setOpen(open === ix ? null : ix)} data-testid={`edit-step-${ix}`}>
                    {open === ix ? 'Cerrar' : 'Editar'}<span className="visually-hidden"> {stepName(s)}</span>
                  </button>
                  <ItemButtons name={stepName(s)} index={ix} total={def.steps.length} noun="el paso " idBase={`stp-${s.id}`}
                    onUp={() => move(ix, -1)} onDown={() => move(ix, 1)}
                    onRemove={() => (dependents(ix).length ? setAsk(ix) : remove(ix))} />
                </span>
              </div>
              {msgs(ix).length > 0 && <ul className="field-error" data-testid={`step-errors-${ix}`}>{msgs(ix).map((e, k) => <li key={k}><span aria-hidden="true">✖ </span>{e.message_es}</li>)}</ul>}
              {open === ix && (
                known ? (
                  <>
                    {s.op === 'join' && <JoinForm ix={ix} />}
                    {s.op === 'union' && <UnionForm ix={ix} />}
                    {s.op === 'filter' && <FilterForm ix={ix} />}
                    {s.op === 'deduplicate' && <DedupForm ix={ix} />}
                    {s.op === 'aggregate' && <AggregateForm ix={ix} />}
                    {s.op === 'calculate' && <CalculateForm ix={ix} />}
                    {s.op === 'normalize' && <NormalizeForm ix={ix} />}
                    {s.op === 'constant' && <ConstantForm ix={ix} />}
                    {s.op === 'fill_null' && <FillNullForm ix={ix} />}
                  </>
                ) : <p>Este paso avanzado se edita en la Vista avanzada (JSON). Acá se puede reordenar o quitar.</p>
              )}
            </li>
          );
        })}
      </ol>
      <button type="button" className="btn" aria-expanded={menu} onClick={() => setMenu((m) => !m)} data-testid="add-step">Agregar paso</button>
      {menu && (
        <ul className="grid add-menu" data-testid="add-menu">
          {NEW_STEPS.map((t) => (
            <li key={t.op} className="card">
              <h4>{t.title}</h4>
              <p>{t.help}</p>
              <button type="button" className="btn small" onClick={() => add(t.op)} data-testid={`add-${t.op}`}>Agregar «{t.title}»</button>
            </li>
          ))}
        </ul>
      )}
      <h3>Qué cuenta el operador como «filas procesadas»</h3>
      <SelectField path="summary.processed_input" label="Fuente cuyas filas se cuentan como procesadas" required value={def.summary.processed_input}
        options={ds.filter((o) => o.group === 'Fuentes')} onChange={(v) => change((d) => { if (v) d.summary.processed_input = v; else delete d.summary.processed_input; })} />
      {ask !== null && (
        <ConfirmDialog title="Quitar paso"
          message={`¿Quitar “${stepName(def.steps[ask] as StepDef)}”? ${dependents(ask).map((d) => `“${stepName(d)}”`).join(', ')} lo usa y quedará con errores.`}
          confirmLabel="Quitar paso" onConfirm={() => remove(ask)} onCancel={() => setAsk(null)} />
      )}
    </>
  );
}
