import { useState } from 'react';
import type { ColType, ColumnDef, DateFormat, InputDef } from '../../api/recipeDefinition';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { CheckField, ItemButtons, NumberField, RadioGroup, SelectField, TextField, useEditorCtx } from './fields';
import { CleaningEditor } from './CleaningEditor';
import { columnNameFromHeader, columnUsed, isReferenced, newId, renameFromLabel, slugId } from './model';

const TYPES = [
  { value: 'string', label: 'Texto / Identificador' },
  { value: 'integer', label: 'Número entero' },
  { value: 'decimal', label: 'Importe / decimal' },
  { value: 'date', label: 'Fecha' },
];
const DATE_FORMATS: { value: DateFormat; label: string }[] = [
  { value: '%d/%m/%Y', label: 'día/mes/año (31/12/2026)' },
  { value: '%Y-%m-%d', label: 'año-mes-día (2026-12-31)' },
  { value: '%d-%m-%Y', label: 'día-mes-año (31-12-2026)' },
  { value: '%d.%m.%Y', label: 'día.mes.año (31.12.2026)' },
  { value: '%Y%m%d', label: 'año mes día sin separadores (20261231)' },
];
function newColumn(i: InputDef): ColumnDef {
  const taken = i.columns.map((c) => c.name);
  let n = 1;
  while (taken.includes(`columna_${n}`)) n += 1;
  return { name: `columna_${n}`, header: '', required: true, allow_null: false };
}

function ColumnRow({ ix, cx, total }: { ix: number; cx: number; total: number }) {
  const { def, change } = useEditorCtx();
  const [editing, setEditing] = useState(false);
  const input = def.inputs[ix] as InputDef;
  const c = input.columns[cx] as ColumnDef;
  const p = `inputs.${ix}.columns.${cx}`;
  const set = (fn: (c: ColumnDef) => void) => change((d) => fn(d.inputs[ix]!.columns[cx]!));
  const move = (dir: -1 | 1) => change((d) => {
    const l = d.inputs[ix]!.columns; const j = cx + dir;
    [l[cx], l[j]] = [l[j]!, l[cx]!];
  });
  const onHeader = (v: string) => set((col) => {
    const others = input.columns.filter((_, k) => k !== cx).map((x) => x.name);
    const prevAuto = columnNameFromHeader(col.header ?? '', others);
    if ((col.name === prevAuto || /^columna(_\d+)?$/.test(col.name)) && !columnUsed(def, col.name)) col.name = columnNameFromHeader(v, others);
    col.header = v;
  });
  const heading = c.header || `Columna ${cx + 1}`;
  return (
    <>
      <tr data-testid={`col-${ix}-${cx}`}>
        <th scope="row">{cx + 1}</th>
        <td><TextField path={`${p}.header`} label={`Título en el Excel de la columna ${cx + 1}`} hideLabel value={c.header} onChange={onHeader} /></td>
        <td><SelectField path={`${p}.type`} label={`Tipo de ${heading}`} hideLabel value={c.type} options={TYPES}
          onChange={(v) => set((col) => {
            col.type = v as ColType | undefined;
            if (v !== 'string') delete col.normalize;
          })} /></td>
        <td><CheckField label="Obligatoria" checked={c.required} onChange={(v) => set((col) => { col.required = v; })} /></td>
        <td><CheckField label="Puede estar vacía" checked={c.allow_null === true} onChange={(v) => set((col) => { col.allow_null = v; })} /></td>
        <td>
          <button type="button" className="btn small" aria-expanded={editing} onClick={() => setEditing((e) => !e)}>
            Editar<span className="visually-hidden"> {heading}</span>
          </button>
          <ItemButtons name={heading} index={cx} total={total} noun="columna " onUp={() => move(-1)} onDown={() => move(1)}
            onRemove={() => change((d) => { d.inputs[ix]!.columns.splice(cx, 1); })} />
        </td>
      </tr>
      {editing && (
        <tr><td colSpan={6}>
          <div className="subpanel">
            <TextField path={`${p}.name`} label="Nombre en la receta" value={c.name} hint="Minúsculas, números y guion bajo. Para cruzar dos fuentes, la columna tiene que llamarse igual en ambas."
              onChange={(v) => set((col) => { col.name = v; })} onBlur={() => set((col) => { col.name = slugId(col.name, 63) || col.name; })} />
            {c.type === 'decimal' && (
              <>
                <NumberField path={`${p}.scale`} label="Cantidad de decimales" required min={0} max={10} value={c.scale} onChange={(v) => set((col) => { col.scale = v; })} />
                <RadioGroup path={`${p}.decimal_separator`} legend="Separador decimal que trae el archivo" required value={c.decimal_separator}
                  options={[{ value: ',', label: 'Coma (1234,50)' }, { value: '.', label: 'Punto (1234.50)' }]}
                  onChange={(v) => set((col) => { col.decimal_separator = v as ',' | '.'; })} />
                <SelectField path={`${p}.thousands_separator`} label="Separador de miles (si lo trae)" value={c.thousands_separator ?? ''} placeholder="Sin separador"
                  options={[{ value: '.', label: 'Punto' }, { value: ',', label: 'Coma' }]}
                  onChange={(v) => set((col) => { if (v) col.thousands_separator = v as '.' | ','; else delete col.thousands_separator; })} />
              </>
            )}
            {c.type === 'date' && (
              <fieldset className="field" data-path={`${p}.date_formats`}>
                <legend>Formatos de fecha aceptados *</legend>
                {DATE_FORMATS.map((f) => (
                  <CheckField key={f.value} label={f.label} checked={!!c.date_formats?.includes(f.value)}
                    onChange={(on) => set((col) => {
                      const cur = col.date_formats ?? [];
                      col.date_formats = on ? [...cur, f.value] : cur.filter((x) => x !== f.value);
                    })} />
                ))}
              </fieldset>
            )}
            {c.type === 'string' && (
              <CleaningEditor legend="Limpieza del texto" value={c.normalize}
                onChange={(v) => set((col) => { if (v) col.normalize = v; else delete col.normalize; })} />
            )}
            <p className="hint">Obligatoria: el archivo tiene que tener esta columna. Puede estar vacía: se admiten filas sin valor. Las filas sin valor en una columna clave de un cruce se informan según lo que elijas en Combinaciones.</p>
          </div>
        </td></tr>
      )}
    </>
  );
}

function SourceCard({ ix, total, onAsk }: { ix: number; total: number; onAsk: (ix: number) => void }) {
  const { def, change, errors } = useEditorCtx();
  const [open, setOpen] = useState(true);
  const i = def.inputs[ix] as InputDef;
  const p = `inputs.${ix}`;
  const set = (fn: (i: InputDef) => void) => change((d) => fn(d.inputs[ix]!));
  const nErr = errors.filter((e) => e.path.startsWith(`${p}.`) || e.path === p).length;
  const move = (dir: -1 | 1) => change((d) => { const j = ix + dir; [d.inputs[ix], d.inputs[j]] = [d.inputs[j]!, d.inputs[ix]!]; });
  return (
    <section className="card source" data-testid={`source-card-${ix}`} aria-label={`Fuente ${ix + 1}: ${i.label || 'sin nombre'}`}>
      <div className="source-head">
        <h3>
          <button type="button" className="link-btn" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
            Fuente {ix + 1} de {total}: {i.label || 'sin nombre'}
          </button>{' '}
          {nErr > 0 && <span className="badge tone-error">✖ {nErr} {nErr === 1 ? 'error' : 'errores'}</span>}
        </h3>
        <ItemButtons name={i.label || `fuente ${ix + 1}`} index={ix} total={total} noun="la fuente " onUp={() => move(-1)} onDown={() => move(1)} onRemove={() => onAsk(ix)} />
      </div>
      {open && (
        <>
          <TextField path={`${p}.label`} label="Nombre visible para el operador" required maxLength={60} value={i.label}
            onChange={(v) => set((x) => { x.label = v; })} onBlur={() => change((d) => renameFromLabel(d, 'input', ix))} />
          <TextField path={`${p}.help`} label="Ayuda para el operador" maxLength={300} multiline value={i.help}
            hint="Se muestra en «¿Qué archivo tengo que subir?». Máximo 300 caracteres." onChange={(v) => set((x) => { x.help = v; })} />
          {!i.help.trim() && <p className="hint">⚠ El operador va a ver la zona de carga sin explicación.</p>}
          <TextField path={`${p}.sheet`} label="Hoja del Excel" required value={typeof i.sheet === 'number' ? String(i.sheet) : i.sheet}
            hint="Tiene que coincidir con el nombre de la pestaña, incluidas mayúsculas y espacios." onChange={(v) => set((x) => { x.sheet = v; })} />
          <NumberField path={`${p}.header_row`} label="Fila donde están los títulos" required min={1} value={i.header_row}
            hint="Contá desde arriba: 1 es la primera fila. No asumimos que sea la primera." onChange={(v) => set((x) => { x.header_row = v; })} />
          <CheckField label="Acepta varios archivos" checked={!!i.multiple}
            hint="Todos los archivos tienen que tener la misma hoja, la misma fila de títulos y las mismas columnas. El operador los carga y se apilan en el orden en que los suba."
            onChange={(on) => set((x) => { if (on) x.multiple = { max_files: 20 }; else x.multiple = null; })} testId={`multiple-${ix}`} />
          {i.multiple && (
            <div className="subpanel">
              <NumberField path={`${p}.multiple.max_files`} label="Cantidad máxima de archivos" required min={2} max={50} value={i.multiple.max_files}
                hint="De 2 a 50." onChange={(v) => set((x) => { if (x.multiple) x.multiple.max_files = v; })} />
              <CheckField label="Agregar una columna que indique de qué archivo viene cada fila" checked={!!i.multiple.source_column}
                hint="Va a mostrar “1”, “2”… según el orden de carga, no el nombre del archivo."
                onChange={(on) => set((x) => { if (x.multiple) { if (on) x.multiple.source_column = 'archivo_origen'; else delete x.multiple.source_column; } })} />
              {i.multiple.source_column !== undefined && (
                <TextField path={`${p}.multiple.source_column`} label="Nombre de la columna" value={i.multiple.source_column}
                  onChange={(v) => set((x) => { if (x.multiple) x.multiple.source_column = v; })} />
              )}
            </div>
          )}
          <h4>Columnas del archivo</h4>
          {i.columns.length === 0 && <p>Todavía no definiste columnas. Agregá la primera.</p>}
          {i.columns.length > 0 && (
            <div className="table-wrap">
              <table className="cols">
                <thead><tr>
                  <th scope="col">#</th><th scope="col">Título en el Excel *</th><th scope="col">Tipo *</th>
                  <th scope="col">Obligatoria</th><th scope="col">Puede estar vacía</th><th scope="col">Acciones</th>
                </tr></thead>
                <tbody>{i.columns.map((_, cx) => <ColumnRow key={cx} ix={ix} cx={cx} total={i.columns.length} />)}</tbody>
              </table>
            </div>
          )}
          <button type="button" className="btn small" onClick={() => set((x) => { x.columns.push(newColumn(x)); })} data-testid={`add-column-${ix}`}>Agregar columna</button>
        </>
      )}
    </section>
  );
}

export function SourcesStep() {
  const { def, change, announce } = useEditorCtx();
  const [ask, setAsk] = useState<number | null>(null);
  function add() {
    change((d) => {
      d.inputs.push({ id: newId(d, 'fuente'), label: '', help: '', required: true, formats: ['xlsx'], columns: [] });
    });
    announce(`Fuente ${def.inputs.length + 1} agregada.`);
  }
  function remove(ix: number) {
    change((d) => {
      const id = d.inputs[ix]!.id;
      d.inputs.splice(ix, 1);
      if (d.summary.processed_input === id) delete d.summary.processed_input;
    });
    setAsk(null);
    announce('Fuente quitada.');
  }
  const target = ask !== null ? def.inputs[ask] : undefined;
  return (
    <>
      <p>Cada fuente es un archivo (o varios apilados) que el operador va a cargar.</p>
      {def.inputs.length === 0 && <p data-testid="sources-empty">Todavía no definiste ninguna fuente. Agregá la primera para empezar.</p>}
      {def.inputs.map((_, ix) => (
        <SourceCard key={ix} ix={ix} total={def.inputs.length} onAsk={(k) => (isReferenced(def, def.inputs[k]!.id) ? setAsk(k) : remove(k))} />
      ))}
      <button type="button" className="btn" onClick={add} disabled={def.inputs.length >= 10} data-testid="add-source">Agregar fuente</button>
      {target && (
        <ConfirmDialog title="Quitar fuente"
          message={`¿Quitar “${target.label || 'esta fuente'}”? Hay pasos o salidas que la usan y quedarán con errores.`}
          confirmLabel="Quitar fuente" onConfirm={() => remove(ask as number)} onCancel={() => setAsk(null)} />
      )}
    </>
  );
}
