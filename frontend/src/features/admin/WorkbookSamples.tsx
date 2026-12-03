import { createContext, useContext, useEffect, useRef, useState } from 'react';
import type { Dispatch, SetStateAction } from 'react';
import { api } from '../../api/client';
import type { ExcelInspection, RecipeError } from '../../api/adminTypes';
import type { ColumnDef, InputDef, RecipeDefinition } from '../../api/recipeDefinition';
import { Alert } from '../../components/Alert';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { errorMessage } from '../../messages/catalog';
import { NumberField, SelectField, TextField, useEditorCtx } from './fields';
import { columnNameFromHeader, columnUsed, slugId, uniqueName } from './model';

export interface WorkbookSample {
  file: File;
  info: ExcelInspection;
  inspection?: ExcelInspection;
  selected: string[];
  applied?: string;
  busy?: boolean;
  error?: string;
}
export type WorkbookSamples = Record<string, WorkbookSample>;
export const WorkbookSamplesCtx = createContext<{
  samples: WorkbookSamples; setSamples: Dispatch<SetStateAction<WorkbookSamples>>;
} | null>(null);
export function useWorkbookSamples() {
  const ctx = useContext(WorkbookSamplesCtx);
  if (!ctx) throw new Error('WorkbookSamplesCtx ausente');
  return ctx;
}

const norm = (s: string) => s.trim().replace(/\s+/g, ' ').toLowerCase();
const selectionKey = (input: InputDef, selected: string[]) => JSON.stringify([input.sheet, input.header_row, selected]);
const matches = (input: InputDef, sample: WorkbookSample) =>
  sample.inspection?.sheet === input.sheet && sample.inspection?.header_row === input.header_row;

/** Las muestras solo viven durante la edición; nunca van al JSON, localStorage ni al guardado. */
export function workbookSampleErrors(def: RecipeDefinition, samples: WorkbookSamples): RecipeError[] {
  return def.inputs.flatMap((input, ix) => {
    const sample = samples[input.id];
    if (!sample) return [];
    const source = `«${input.label || sample.info.filename}»`;
    const p = `inputs.${ix}`;
    let message: string | undefined;
    let path = `${p}.columns`;
    let code = 'SAMPLE_PENDING';
    if (sample.error) {
      message = `No se pudo leer la muestra de ${source}. Usá «Reintentar lectura» o cambiá el Excel de muestra.`;
      path = `${p}.sample_retry`;
      code = 'SAMPLE_INVALID';
    } else if (input.sheet === undefined || input.sheet === '') {
      message = `Elegí la hoja del Excel de ${source}.`;
      path = `${p}.sheet`;
    } else if (!input.header_row || input.header_row < 1 || !Number.isInteger(input.header_row)) {
      message = `Indicá la fila de títulos de ${source} con un número entero desde 1.`;
      path = `${p}.header_row`;
    } else if (sample.busy || !matches(input, sample)) {
      message = `Esperá a que termine la lectura de las columnas de ${source}.`;
    } else if (!sample.inspection!.columns.length) {
      message = `La fila ${input.header_row} de ${source} no tiene títulos. Elegí otra fila de encabezados.`;
      path = `${p}.header_row`;
      code = 'SAMPLE_INVALID';
    } else if (!sample.inspection!.columns.some((c) => c.selectable)) {
      message = `Los títulos de ${source} están repetidos o no son válidos. Corregilos y usá «Cambiar Excel de muestra».`;
      path = `${p}.sample`;
      code = 'SAMPLE_INVALID';
    } else if (!sample.selected.length) {
      message = `Marcá al menos una columna de ${source} y después pulsá «Usar columnas seleccionadas».`;
    } else if (sample.applied !== selectionKey(input, sample.selected)) {
      message = `En ${source} hay ${sample.selected.length} ${sample.selected.length === 1 ? 'columna seleccionada' : 'columnas seleccionadas'}. Pulsá «Usar columnas seleccionadas» para confirmarlas.`;
      path = `${p}.columns.apply`;
    }
    return message ? [{ path, code, message_es: message }] : [];
  });
}

/** Una muestra sin confirmar explica por qué faltan columnas; no mostrar también el error genérico. */
export function mergeWorkbookSampleErrors(def: RecipeDefinition, errors: RecipeError[], sampleErrors: RecipeError[]): RecipeError[] {
  const covered = new Set(sampleErrors.map((e) => e.path));
  for (const e of sampleErrors) {
    const ix = /^inputs\.(\d+)\./.exec(e.path)?.[1];
    if (ix !== undefined && def.inputs[Number(ix)]?.columns.length === 0) covered.add(`inputs.${ix}.columns`);
  }
  return [...errors.filter((e) => !covered.has(e.path)), ...sampleErrors];
}

/** Reutiliza nombres, tipos y limpiezas ya configurados cuando el encabezado sigue presente. */
export function detectedColumns(input: InputDef, inspection: ExcelInspection, selected: string[]): ColumnDef[] {
  const chosen = inspection.columns.filter((c) => c.selectable && selected.includes(c.header));
  const existing = new Map(input.columns.map((c) => [norm(c.header ?? c.name), c]));
  const taken = chosen.flatMap((c) => { const prev = existing.get(norm(c.header)); return prev ? [prev.name] : []; });
  return chosen.map((c) => {
    const prev = existing.get(norm(c.header));
    if (prev) return { ...prev, header: c.header };
    const name = columnNameFromHeader(c.header, taken);
    taken.push(name);
    return { name, header: c.header, type: 'string', required: true, allow_null: true };
  });
}

function newSource(def: RecipeDefinition, filename: string): InputDef {
  const label = filename.replace(/\.xlsx$/i, '').slice(0, 60) || 'Excel';
  const base = slugId(label) || 'excel';
  const id = uniqueName(base.length < 2 ? `excel_${base}` : base, [...def.inputs.map((i) => i.id), ...def.steps.map((s) => s.id)]);
  return { id, label, help: '', required: true, formats: ['xlsx'], columns: [] };
}

export function ExcelSamplesUpload() {
  const { def, change, readOnly, announce } = useEditorCtx();
  const { setSamples } = useWorkbookSamples();
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);
  const picker = useRef<HTMLInputElement>(null);
  const latest = useRef(def);
  latest.current = def;
  const active = useRef(false);
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);

  async function load(files: File[]) {
    if (active.current || readOnly || !files.length) return;
    if (files.length + def.inputs.length > 10) {
      setErrors(['Podés definir hasta 10 fuentes. Elegí menos archivos o quitá una fuente.']);
      return;
    }
    active.current = true;
    setBusy(true);
    setErrors([]);
    const ctrl = new AbortController();
    controller.current = ctrl;
    const results = await Promise.allSettled(files.map((file) => api.admin.inspectExcel(file, undefined, undefined, ctrl.signal)));
    if (ctrl.signal.aborted) return;
    const draft = { ...latest.current, inputs: [...latest.current.inputs] };
    const added: InputDef[] = [];
    const samples: WorkbookSamples = {};
    const failures: string[] = [];
    results.forEach((result, n) => {
      const file = files[n]!;
      if (result.status === 'rejected') { failures.push(`${file.name}: ${errorMessage(result.reason, { file: file.name })}`); return; }
      if (draft.inputs.length >= 10) { failures.push(`${file.name}: se alcanzó el máximo de 10 fuentes.`); return; }
      const source = newSource(draft, result.value.filename);
      draft.inputs.push(source);
      added.push(source);
      samples[source.id] = { file, info: result.value, selected: [] };
    });
    if (added.length) {
      change((d) => { d.inputs.push(...added); });
      setSamples((cur) => ({ ...cur, ...samples }));
      announce(`Se leyeron ${added.length} Excel. Elegí una hoja y la fila de títulos en cada fuente.`);
    }
    setErrors(failures);
    active.current = false;
    setBusy(false);
  }

  if (readOnly) return null;
  return (
    <section className="card excel-import" aria-label="Cargar Excel de muestra">
      <h3>Empezá por tus archivos Excel</h3>
      <p>Cargá uno o varios Excel de muestra. Después elegí la hoja, indicá la fila de títulos y seleccioná las columnas que necesitás.</p>
      <p className="hint">También podés usar varias hojas del mismo Excel. Los archivos de muestra se usan para configurar la receta; para probarla y ejecutarla se cargan en los pasos correspondientes.</p>
      <button type="button" className="btn primary" disabled={busy || def.inputs.length >= 10} onClick={() => picker.current?.click()}>
        {busy ? 'Leyendo archivos…' : 'Cargar Excel de muestra'}
      </button>
      <input ref={picker} type="file" multiple accept=".xlsx" className="visually-hidden" tabIndex={-1}
        aria-label="Excel de muestra" disabled={busy} data-testid="sample-files"
        onChange={(e) => { const files = Array.from(e.target.files ?? []); e.target.value = ''; void load(files); }} />
      {busy && <p role="status">Leyendo las hojas de los archivos…</p>}
      {errors.length > 0 && <Alert tone="error" title="Hay archivos que no pudimos leer" assertive><ul>{errors.map((e, n) => <li key={n}>{e}</li>)}</ul></Alert>}
    </section>
  );
}

export function ExcelSourceSetup({ ix }: { ix: number }) {
  const { def, change, readOnly, announce } = useEditorCtx();
  const { samples, setSamples } = useWorkbookSamples();
  const input = def.inputs[ix]!;
  const id = input.id;
  const sample = samples[id];
  const file = sample?.file;
  const sheet = input.sheet;
  const row = input.header_row;
  const p = `inputs.${ix}`;
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [retry, setRetry] = useState(0);
  const [confirm, setConfirm] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const latest = useRef(input);
  latest.current = input;
  const attachCtrl = useRef<AbortController | null>(null);
  useEffect(() => () => attachCtrl.current?.abort(), []);
  const patch = (fn: (s: WorkbookSample) => WorkbookSample) => setSamples((cur) => cur[id] ? { ...cur, [id]: fn(cur[id]!) } : cur);

  useEffect(() => {
    if (!file || typeof sheet !== 'string' || !sheet || !row || !Number.isInteger(row) || row < 1 || readOnly) return;
    if (sample?.inspection && matches(input, sample) && !sample.error) {
      if (sample.busy) setSamples((cur) => cur[id] ? { ...cur, [id]: { ...cur[id]!, busy: false } } : cur);
      return;
    }
    const ctrl = new AbortController();
    setSamples((cur) => cur[id] ? { ...cur, [id]: { ...cur[id]!, busy: true, error: undefined } } : cur);
    const timer = setTimeout(() => {
      api.admin.inspectExcel(file, sheet, row, ctrl.signal).then((inspection) => {
        if (ctrl.signal.aborted) return;
        const existing = latest.current.columns.map((c) => norm(c.header ?? c.name));
        const available = inspection.columns.filter((c) => c.selectable);
        const selected = available.filter((c) => !existing.length || existing.includes(norm(c.header))).map((c) => c.header);
        setSamples((cur) => cur[id]?.file === file ? { ...cur, [id]: { ...cur[id]!, inspection, selected, applied: undefined, busy: false } } : cur);
      }).catch((e: unknown) => {
        if (ctrl.signal.aborted) return;
        setSamples((cur) => cur[id]?.file === file ? { ...cur, [id]: { ...cur[id]!, busy: false, error: errorMessage(e, { file: file.name }) } } : cur);
      });
    }, 300);
    return () => { ctrl.abort(); clearTimeout(timer); };
  }, [id, file, sheet, row, retry, readOnly, setSamples]);

  async function attach(next: File) {
    if (loading || readOnly) return;
    setLoading(true); setLoadError(null);
    const ctrl = new AbortController();
    attachCtrl.current = ctrl;
    try {
      const info = await api.admin.inspectExcel(next, undefined, undefined, ctrl.signal);
      if (ctrl.signal.aborted) return;
      const current = latest.current;
      const chosen = typeof current.sheet === 'number' ? info.sheets.filter((s) => !s.hidden)[current.sheet]?.name
        : info.sheets.find((s) => s.name === current.sheet)?.name;
      change((d) => { const source = d.inputs.find((i) => i.id === id); if (source) source.sheet = chosen; });
      setSamples((cur) => ({ ...cur, [id]: { file: next, info, selected: [] } }));
    } catch (e) {
      if (!ctrl.signal.aborted) setLoadError(errorMessage(e, { file: next.name }));
    } finally { if (!ctrl.signal.aborted) setLoading(false); }
  }

  function apply() {
    if (!sample?.inspection || !matches(input, sample) || sample.busy || !sample.selected.length) return;
    const columns = detectedColumns(input, sample.inspection, sample.selected);
    change((d) => {
      const source = d.inputs.find((i) => i.id === id);
      if (!source) return;
      source.columns = columns;
      source.example_filename = sample.info.filename.slice(0, 120);
      if (!source.help.trim()) source.help = `Hoja «${source.sheet}», títulos en la fila ${source.header_row}.`;
    });
    patch((s) => ({ ...s, applied: selectionKey(input, sample.selected) }));
    setConfirm(false);
    announce(`${columns.length} ${columns.length === 1 ? 'columna aplicada' : 'columnas aplicadas'} a ${input.label}. Podés revisar sus tipos y limpiezas.`);
  }
  function requestApply() {
    if (!sample?.inspection) return;
    const columns = detectedColumns(input, sample.inspection, sample.selected);
    if (input.columns.some((c) => !columns.some((n) => n.name === c.name) && columnUsed(def, c.name))) setConfirm(true);
    else apply();
  }
  function anotherSheet() {
    if (!sample || def.inputs.length >= 10) return;
    const source = newSource(def, `${input.label} otra hoja.xlsx`);
    change((d) => { d.inputs.push(source); });
    setSamples((cur) => ({ ...cur, [source.id]: { file: sample.file, info: sample.info, selected: [] } }));
    announce('Fuente agregada. Elegí otra hoja del mismo Excel.');
  }

  const current = sample && matches(input, sample) && !sample.busy ? sample.inspection : undefined;
  const applied = sample?.applied === selectionKey(input, sample?.selected ?? []);
  return (
    <div className="excel-source-setup">
      {!readOnly && (
        <div className="subpanel" data-path={`${p}.sample`}>
          {sample ? <p><strong>Excel de muestra:</strong> {sample.file.name}</p> : <p>Cargá un Excel de muestra para elegir sus hojas y detectar las columnas sin escribirlas.</p>}
          <button type="button" className="btn small" disabled={loading} onClick={() => picker.current?.click()}>
            {loading ? 'Leyendo Excel…' : sample ? 'Cambiar Excel de muestra' : 'Detectar hojas desde un Excel'}
          </button>
          <input ref={picker} type="file" accept=".xlsx" className="visually-hidden" tabIndex={-1}
            aria-label={`Excel de muestra para ${input.label || `fuente ${ix + 1}`}`} disabled={loading}
            onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void attach(f); }} />
          {loadError && <p role="alert" className="field-error">{loadError}</p>}
        </div>
      )}
      {sample ? (
        <SelectField path={`${p}.sheet`} label="Hoja del Excel" required value={typeof sheet === 'string' ? sheet : undefined}
          options={sample.info.sheets.map((s) => ({ value: s.name, label: `${s.name}${s.hidden ? ' (oculta)' : ''}` }))}
          placeholder="Elegí una hoja del archivo"
          hint="Estos nombres se leyeron del Excel. Podés usar otra hoja del mismo archivo agregando una fuente."
          onChange={(v) => change((d) => { d.inputs[ix]!.sheet = v; })} />
      ) : (
        <TextField path={`${p}.sheet`} label="Hoja del Excel" required value={typeof sheet === 'number' ? String(sheet) : sheet}
          hint="Podés cargar un Excel de muestra para elegir la hoja sin escribir su nombre. La configuración manual debe coincidir con la pestaña del archivo."
          onChange={(v) => change((d) => { d.inputs[ix]!.sheet = v; })} />
      )}
      <NumberField path={`${p}.header_row`} label="Fila donde están los títulos" required min={1} value={row}
        hint={row ? `Los datos se leen desde la fila ${row + 1} hacia abajo.` : 'Contá desde arriba: 1 es la primera fila. Los datos empiezan en la fila siguiente.'}
        onChange={(v) => change((d) => { d.inputs[ix]!.header_row = v; })} />
      {sample && !readOnly && <button type="button" className="btn small" disabled={def.inputs.length >= 10} onClick={anotherSheet}>Usar otra hoja de este Excel</button>}
      {sample?.busy && <p role="status">Leyendo los títulos y una muestra de las filas siguientes…</p>}
      {sample?.error && <Alert tone="error" title="No pudimos leer las columnas" assertive><p>{sample.error}</p><button type="button" className="btn small" data-path={`${p}.sample_retry`} onClick={() => setRetry((n) => n + 1)}>Reintentar lectura</button></Alert>}
      {current && (
        <section className="subpanel" data-path={`${p}.columns`} tabIndex={-1} aria-label={`Columnas detectadas en ${input.label}`}>
          <h4>Columnas detectadas en «{current.sheet}» · fila {current.header_row}</h4>
          <p>Marcá las columnas que querés usar en la receta. La vista previa muestra hasta cinco filas de la muestra.</p>
          {current.blank_headers.length > 0 && <p className="reason">Se omitieron columnas sin título: {current.blank_headers.join(', ')}. Si contienen datos necesarios, corregí los títulos en el Excel.</p>}
          {!current.columns.length && <p role="status">No hay títulos en esta fila. Indicá otra fila de encabezados.</p>}
          {current.columns.length > 0 && (
            <>
              <div className="row-actions">
                <button type="button" className="btn small" disabled={readOnly} onClick={() => patch((s) => ({ ...s, selected: current.columns.filter((c) => c.selectable).map((c) => c.header) }))}>Seleccionar todas</button>
                <button type="button" className="btn small" disabled={readOnly} onClick={() => patch((s) => ({ ...s, selected: [] }))}>Desmarcar todas</button>
              </div>
              <div className="table-wrap"><table className="cols detected-columns">
                <caption className="visually-hidden">Columnas y ejemplos de la hoja {current.sheet}</caption>
                <thead><tr><th scope="col">Usar</th><th scope="col">Columna</th><th scope="col">Título del Excel</th><th scope="col">Ejemplos de datos</th></tr></thead>
                <tbody>{current.columns.map((c) => (
                  <tr key={c.letter}>
                    <td><input type="checkbox" aria-label={`Usar ${c.header} (columna ${c.letter})`} checked={sample!.selected.includes(c.header)} disabled={!c.selectable || readOnly}
                      onChange={(e) => patch((s) => ({ ...s, selected: e.target.checked ? [...s.selected, c.header] : s.selected.filter((h) => h !== c.header) }))} /></td>
                    <td>{c.letter}</td><th scope="row">{c.header}
                      {c.reason === 'duplicate' && <p className="field-error">Título repetido: corregilo en el Excel para poder elegir esta columna.</p>}
                      {c.reason === 'invalid' && <p className="field-error">El título debe tener hasta 100 caracteres y no contener caracteres de control.</p>}
                    </th>
                    <td>{c.sample.filter((v) => v !== '').join(' · ') || 'Sin valores en la muestra'}</td>
                  </tr>
                ))}</tbody>
              </table></div>
              <p>{sample!.selected.length} {sample!.selected.length === 1 ? 'columna seleccionada' : 'columnas seleccionadas'}. Las nuevas se incorporan como Texto / Identificador; revisá sus tipos debajo para calcular importes o fechas.</p>
              <div className={`sample-confirmation${!applied ? ' pending' : ''}`}>
                {!applied && <p id={`confirm-columns-${ix}`} role="status">
                  {sample!.selected.length
                    ? `Falta confirmar la selección de «${input.label}». Pulsá «Usar columnas seleccionadas» para incorporarla a la receta.`
                    : `Marcá al menos una columna de «${input.label}» para poder confirmar la selección.`}
                </p>}
                <button type="button" className={`btn${!applied && sample!.selected.length ? ' primary' : ''}`}
                  data-path={`${p}.columns.apply`} aria-describedby={!applied ? `confirm-columns-${ix}` : undefined}
                  disabled={!sample!.selected.length || readOnly || applied} onClick={requestApply}>
                  {applied ? 'Columnas aplicadas' : 'Usar columnas seleccionadas'}
                </button>
              </div>
              <p className="hint">Al actualizar, las columnas que conservan su título mantienen los tipos y las limpiezas configuradas. Las transformaciones antes y después del cruce se configuran en Combinaciones.</p>
            </>
          )}
        </section>
      )}
      {confirm && <ConfirmDialog title="Actualizar columnas de la fuente"
        message="Vas a quitar columnas que usan otros pasos o salidas. Sus configuraciones quedarán con errores hasta que elijas otras columnas. Las columnas que conservás mantienen sus tipos y limpiezas."
        confirmLabel="Actualizar columnas" onConfirm={apply} onCancel={() => setConfirm(false)} />}
    </div>
  );
}
