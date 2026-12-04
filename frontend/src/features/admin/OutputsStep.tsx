import { useLayoutEffect, useState } from 'react';
import type { NumberFormat, OutputColumnDef, OutputSheetDef } from '../../api/recipeDefinition';
import { ItemButtons, RadioGroup, SelectField, TextField, useEditorCtx, CheckList } from './fields';
import { availableDatasets, schemaMap, type ColInfo } from './model';
import { CleaningEditor } from './CleaningEditor';

const FORMATS: { value: NumberFormat; label: string }[] = [
  { value: '#,##0.00', label: 'Importe con miles y 2 decimales (1.234,50)' },
  { value: '0.00', label: 'Número con 2 decimales (1234,50)' },
  { value: '0.00%', label: 'Porcentaje (12,34 %)' },
  { value: '#,##0', label: 'Entero con miles (1.234)' },
  { value: '0', label: 'Entero (1234)' },
  { value: 'dd/mm/yyyy', label: 'Fecha (31/12/2026)' },
  { value: '@', label: 'Texto' },
];

function OutputColumn({ ix, cx, total, cols }: { ix: number; cx: number; total: number; cols: ColInfo[] }) {
  const { def, change, focusRequest, readOnly } = useEditorCtx();
  const [open, setOpen] = useState(false);
  const sh = def.outputs.sheets[ix]!;
  const c = sh.columns[cx]!;
  const p = `outputs.sheets.${ix}.columns.${cx}`;
  const type = cols.find((col) => col.name === c.source)?.type;
  const set = (fn: (col: OutputColumnDef) => void) => change((d) => fn(d.outputs.sheets[ix]!.columns[cx]!));
  useLayoutEffect(() => {
    if (focusRequest?.path.startsWith(`${p}.normalize`)) setOpen(true);
  }, [focusRequest, p]);
  const move = (dir: -1 | 1) => change((d) => {
    const list = d.outputs.sheets[ix]!.columns;
    [list[cx], list[cx + dir]] = [list[cx + dir]!, list[cx]!];
  });
  return (
    <li data-testid={`ocol-${ix}-${cx}`}>
      <TextField path={`${p}.header`} label={`Título en el reporte de «${cols.find((k) => k.name === c.source)?.label ?? c.source}»`} required value={c.header}
        onChange={(v) => set((col) => { col.header = v; })} />
      <SelectField path={`${p}.number_format`} label="Formato" value={c.number_format} placeholder="Sin formato especial" options={FORMATS}
        onChange={(v) => set((col) => { if (v) col.number_format = v as NumberFormat; else delete col.number_format; })} />
      {(type === 'string' || !!c.normalize?.length) && (
        <>
          <button type="button" className="btn small" aria-expanded={open} onClick={() => setOpen((v) => !v)}>
            Posprocesar celdas<span className="visually-hidden"> de «{c.header}»</span>
            {!!c.normalize?.length && <span> ({c.normalize.length})</span>}
          </button>
          {open && (
            <div className="subpanel">
              <CleaningEditor legend={`Posprocesamiento de «${c.header}»`} path={`${p}.normalize`} value={c.normalize}
                hint={`Se aplica solo a las celdas de esta columna en la hoja «${sh.sheet_name || 'sin nombre'}», después de los cruces y cálculos. Podés configurar otras reglas para las demás columnas.`}
                onChange={(v) => set((col) => { if (v) col.normalize = v; else delete col.normalize; })} />
              {!!c.normalize?.length && <button type="button" className="btn small" disabled={readOnly}
                onClick={() => set((col) => { delete col.normalize; })}>Quitar posprocesamiento<span className="visually-hidden"> de «{c.header}»</span></button>}
            </div>
          )}
        </>
      )}
      {type && type !== 'string' && !c.normalize?.length && <p className="hint">Las limpiezas de texto se ofrecen para columnas de texto o identificadores.</p>}
      <ItemButtons name={c.header || c.source} index={cx} total={total} noun="la columna " onUp={() => move(-1)} onDown={() => move(1)}
        onRemove={() => change((d) => {
          const sheet = d.outputs.sheets[ix]!;
          sheet.columns.splice(cx, 1);
          if (sheet.sort_by) {
            sheet.sort_by = sheet.sort_by.filter((x) => x !== c.source);
            if (!sheet.sort_by.length) delete sheet.sort_by;
          }
        })} />
    </li>
  );
}

function Sheet({ ix, total }: { ix: number; total: number }) {
  const { def, change } = useEditorCtx();
  const sh = def.outputs.sheets[ix] as OutputSheetDef;
  const p = `outputs.sheets.${ix}`;
  const set = (fn: (s: OutputSheetDef) => void) => change((d) => fn(d.outputs.sheets[ix]!));
  const ds = availableDatasets(def, def.steps.length).map((o) => ({ value: o.id, label: o.label, group: o.kind === 'source' ? 'Fuentes' : 'Resultados de pasos' }));
  const cols = sh.dataset ? schemaMap(def).get(sh.dataset) ?? [] : [];
  const unused = cols.filter((c) => !sh.columns.some((x) => x.source === c.name));
  const mvSheet = (dir: -1 | 1) => change((d) => { const l = d.outputs.sheets; [l[ix], l[ix + dir]] = [l[ix + dir]!, l[ix]!]; });
  return (
    <section className="card source" data-testid={`sheet-${ix}`} aria-label={`Hoja ${ix + 1}`}>
      <div className="source-head">
        <h3>Hoja {ix + 1}: {sh.sheet_name || 'sin nombre'}</h3>
        <ItemButtons name={sh.sheet_name || `hoja ${ix + 1}`} index={ix} total={total} noun="la hoja " onUp={() => mvSheet(-1)} onDown={() => mvSheet(1)}
          onRemove={() => change((d) => { d.outputs.sheets.splice(ix, 1); })} />
      </div>
      <TextField path={`${p}.sheet_name`} label="Nombre de la hoja" required maxLength={31} value={sh.sheet_name} hint="Excel no admite más de 31 caracteres ni los símbolos [ ] : * ? / \."
        onChange={(v) => set((s) => { s.sheet_name = v; })} />
      <SelectField path={`${p}.dataset`} label="Datos de" required value={sh.dataset} options={ds}
        onChange={(v) => set((s) => { s.dataset = v; s.columns = []; delete s.sort_by; })} />
      <h4>Columnas (en este orden)</h4>
      <p className="hint">Elegí «Posprocesar celdas» en las columnas de texto que quieras modificar en el resultado final. Las columnas sin reglas conservan sus valores.</p>
      {sh.columns.length === 0 && <p>Todavía no agregaste columnas a esta hoja.</p>}
      <ol className="steps">
        {sh.columns.map((c, cx) => <OutputColumn key={c.source} ix={ix} cx={cx} total={sh.columns.length} cols={cols} />)}
      </ol>
      {sh.dataset && (
        <SelectField path={`${p}.columns`} label="Agregar columna" value={undefined} options={unused.map((c) => ({ value: c.name, label: c.label }))}
          placeholder={unused.length ? 'Elegí una columna' : 'No quedan columnas para agregar'}
          onChange={(v) => { if (v) set((s) => { s.columns.push({ source: v, header: cols.find((k) => k.name === v)?.label ?? v }); }); }} />
      )}
      {sh.columns.length > 0 && (
        <CheckList path={`${p}.sort_by`} legend="Ordenar por (de menor a mayor; las celdas vacías van al final)"
          options={sh.columns.map((c) => ({ value: c.source, label: c.header || c.source }))} selected={sh.sort_by ?? []}
          onChange={(v) => set((s) => { if (v.length) s.sort_by = v; else delete s.sort_by; })} />
      )}
    </section>
  );
}

export function OutputsStep() {
  const { def, change } = useEditorCtx();
  const nl = def.outputs.null_label;
  const choice = nl === undefined ? undefined : nl === '' ? 'blank' : 'text';
  return (
    <>
      <TextField path="outputs.file_basename" label="Nombre base del archivo de reporte" required maxLength={60} value={def.outputs.file_basename}
        hint="El nombre final lo arma PianoFlow con proceso, período (si se conoce) y fecha de ejecución. Minúsculas, números y guion bajo."
        onChange={(v) => change((d) => { d.outputs.file_basename = v; })} />
      <RadioGroup path="outputs.null_label" required legend="Cuando una fila no tiene dato en una columna (por ejemplo, un turno sin canal), ¿qué querés ver en el Excel?" value={choice}
        hint="Un vacío no significa «sin problema»: las filas sin coincidencia siempre se informan en «Inconsistencias»."
        options={[{ value: 'blank', label: 'Dejar la celda en blanco' }, { value: 'text', label: 'Mostrar un texto' }]}
        onChange={(v) => change((d) => { d.outputs.null_label = v === 'blank' ? '' : 'Sin dato'; })} />
      {choice === 'text' && (
        <TextField path="outputs.null_label.text" label="Texto para celdas vacías" maxLength={40} value={nl}
          onChange={(v) => change((d) => { d.outputs.null_label = v || 'Sin dato'; })} />
      )}
      <h3>Hojas del reporte</h3>
      {def.outputs.sheets.length === 0 && <p data-testid="sheets-empty">Todavía no definiste ninguna hoja. Agregá al menos una para generar el reporte.</p>}
      {def.outputs.sheets.map((_, ix) => <Sheet key={ix} ix={ix} total={def.outputs.sheets.length} />)}
      <button type="button" className="btn" data-testid="add-sheet"
        onClick={() => change((d) => { d.outputs.sheets.push({ sheet_name: '', columns: [] }); })}>Agregar hoja</button>
      <p className="hint" data-testid="issues-sheet-note">🔒 La hoja de «Inconsistencias» se genera automáticamente: archivo, hoja, fila y motivo de cada registro a revisar. No se puede quitar.</p>
    </>
  );
}
