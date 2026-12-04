// Modelo del asistente: ayudas puras sobre la definición de receta. Sin reglas de negocio financieras:
// solo nombres, referencias entre pasos y comprobaciones de «falta elegir».
import type {
  ColType, ColumnDef, InputDef, JoinDef, JoinKey, Normalizer, NormalizeDef, OutputSheetDef, RecipeDefinition, StepDef,
} from '../../api/recipeDefinition';
import type { RecipeError } from '../../api/adminTypes';
import { normalizerIssue } from '../../lib/normalizers';

// ---------- claves de cruce (ADR-0016 §1) ----------
export const MAX_KEYS = 5;
export const keyLeft = (k: JoinKey): string => (typeof k === 'string' ? k : k.left);
export const keyRight = (k: JoinKey): string => (typeof k === 'string' ? k : k.right);
export const keyCompare = (k: JoinKey): Normalizer[] | undefined => (typeof k === 'string' ? undefined : k.compare);
export const keyAppliesToResult = (k: JoinKey): boolean => typeof k !== 'string' && k.apply_to_result === true;
/** Mismo nombre en ambos lados y sin limpieza para comparar → texto (compatible); si no, objeto. */
export function makeKey(left: string, right: string, compare?: Normalizer[], applyToResult = false): JoinKey {
  const cmp = compare?.length ? compare : undefined;
  if (left === right && left !== '' && !cmp) return left;
  return cmp ? { left, right, compare: cmp, ...(applyToResult ? { apply_to_result: true } : {}) } : { left, right };
}
/** Una clave de texto del mismo nombre en ambos lados (la que se marca con la casilla rápida). */
export const isSameNameKey = (k: JoinKey, name: string) => keyLeft(k) === name && keyRight(k) === name;

export const PENDING_NOTE = 'PENDIENTE_VALIDACIÓN_FUNCIONAL: reglas, claves y políticas sin validar por el sector.';

export const clone = <T,>(v: T): T => JSON.parse(JSON.stringify(v)) as T;

/** Minúsculas, sin acentos, espacios y símbolos → `_`. */
export function slug(text: string, max = 32): string {
  const s = text.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
    .replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '');
  return s.slice(0, max).replace(/_+$/, '');
}
export function slugId(text: string, max = 32): string {
  let s = slug(text, max);
  if (s && !/^[a-z]/.test(s)) s = `x_${s}`.slice(0, max);
  return s;
}
export function uniqueName(base: string, taken: string[], max = 32): string {
  const b = base || 'item';
  if (!taken.includes(b)) return b;
  for (let i = 2; i < 1000; i += 1) {
    const suffix = `_${i}`;
    const c = `${b.slice(0, max - suffix.length)}${suffix}`;
    if (!taken.includes(c)) return c;
  }
  return b;
}

export function emptyDefinition(recipeId: string, name: string, description: string): RecipeDefinition {
  return {
    schema_version: '1.0', recipe_id: recipeId, version: 1, display_name: name, description,
    functional_validation: { status: 'pending', note: PENDING_NOTE },
    inputs: [], steps: [], outputs: { sheets: [] }, summary: {},
  };
}

export const RECIPE_ID_RE = /^[a-z][a-z0-9_]{2,63}$/;

// ---------- datasets y columnas ----------

export interface ColInfo { name: string; label: string; type?: ColType }
export type SchemaMap = Map<string, ColInfo[]>;

export function stepRefs(s: StepDef): string[] {
  const out: string[] = [];
  const any = s as unknown as Record<string, unknown>;
  if (s.op === 'join') { if (s.left) out.push(s.left); if (s.right) out.push(s.right); }
  else if (s.op === 'union') out.push(...s.inputs);
  else if (typeof any.input === 'string') out.push(any.input);
  if (s.op === 'validate' && Array.isArray(any.rules)) {
    for (const r of any.rules as { other_dataset?: string }[]) if (r.other_dataset) out.push(r.other_dataset);
  }
  return out;
}

export function schemaMap(def: RecipeDefinition): SchemaMap {
  const m: SchemaMap = new Map();
  for (const i of def.inputs) {
    const cols: ColInfo[] = i.columns.map((c) => ({ name: c.name, label: c.header || c.name, type: c.type }));
    if (i.multiple?.source_column) cols.push({ name: i.multiple.source_column, label: i.multiple.source_column, type: 'string' });
    m.set(i.id, cols);
  }
  for (const s of def.steps) {
    const any = s as unknown as Record<string, unknown>;
    const inp = (id?: unknown) => (typeof id === 'string' ? m.get(id) ?? [] : []);
    let cols: ColInfo[] = [];
    switch (s.op) {
      case 'join': {
        const l = inp(s.left); const r = inp(s.right);
        const keyNames = new Set(s.on.map(keyRight));
        const rc = r.filter((c) => {
          if (keyNames.has(c.name)) return !!s.right_columns?.includes(c.name) && !l.some((x) => x.name === c.name);
          return !s.right_columns || s.right_columns.includes(c.name);
        });
        cols = [...l, ...rc];
        break;
      }
      case 'union': {
        cols = [...inp(s.inputs[0])];
        if (s.source_column) cols.push({ name: s.source_column, label: s.source_column, type: 'string' });
        break;
      }
      case 'aggregate': {
        const base = inp(s.input);
        cols = [
          ...s.group_by.map((g) => base.find((c) => c.name === g) ?? { name: g, label: g }),
          ...s.measures.filter((x) => x.as).map((x) => ({
            name: x.as, label: x.as,
            type: (x.fn === 'count' ? 'integer' : x.fn === 'mean' ? 'decimal' : base.find((c) => c.name === x.field)?.type) as ColType | undefined,
          })),
        ];
        break;
      }
      case 'calculate':
        cols = [...inp(s.input).filter((c) => !(s.replace && c.name === s.column)), ...(s.column ? [{ name: s.column, label: s.column, type: s.type }] : [])];
        break;
      case 'constant':
        cols = [...inp(s.input).filter((c) => c.name !== s.column), ...(s.column ? [{ name: s.column, label: s.column, type: s.type }] : [])];
        break;
      case 'normalize': {
        const base = inp(s.input);
        cols = [...base];
        for (const [from, to] of Object.entries(s.into ?? {})) {
          if (!to || cols.some((c) => c.name === to)) continue;
          const src = base.find((c) => c.name === from);
          cols.push({ name: to, label: to, type: src?.type ?? 'string' });
        }
        break;
      }
      case 'select':
        cols = inp(any.input).filter((c) => (any.columns as string[] | undefined)?.includes(c.name));
        break;
      case 'rename': {
        const mp = (any.mapping ?? {}) as Record<string, string>;
        cols = inp(any.input).map((c) => (mp[c.name] ? { ...c, name: mp[c.name] as string, label: mp[c.name] as string } : c));
        break;
      }
      default:
        cols = inp(any.input);
    }
    m.set(s.id, cols);
  }
  return m;
}

export function datasetLabel(def: RecipeDefinition, id: string | undefined): string {
  if (!id) return '';
  const i = def.inputs.find((x) => x.id === id);
  if (i) return i.label || 'Fuente sin nombre';
  const s = def.steps.find((x) => x.id === id);
  return s ? stepName(s) : id;
}
export const stepName = (s: StepDef) => s.label?.trim() || s.id;

export interface DatasetOption { id: string; label: string; kind: 'source' | 'step' }
/** Fuentes + resultados de los pasos anteriores a `beforeIndex`. */
export function availableDatasets(def: RecipeDefinition, beforeIndex: number): DatasetOption[] {
  return [
    ...def.inputs.map((i) => ({ id: i.id, label: i.label || 'Fuente sin nombre', kind: 'source' as const })),
    ...def.steps.slice(0, beforeIndex).map((s) => ({ id: s.id, label: stepName(s), kind: 'step' as const })),
  ];
}

export function isReferenced(def: RecipeDefinition, id: string, ignoreStepIndex = -1): boolean {
  if (def.summary.processed_input === id || def.summary.match_step === id || def.summary.match_steps?.includes(id)) return true;
  if (def.outputs.sheets.some((s) => s.dataset === id)) return true;
  return def.steps.some((s, i) => i !== ignoreStepIndex && stepRefs(s).includes(id));
}

const AUTO_ID = /^(fuente|paso)_\d+$/;
export const isAutoId = (id: string) => AUTO_ID.test(id);

export function newId(def: RecipeDefinition, prefix: 'fuente' | 'paso'): string {
  const taken = [...def.inputs.map((i) => i.id), ...def.steps.map((s) => s.id)];
  let n = 1;
  while (taken.includes(`${prefix}_${n}`)) n += 1;
  return `${prefix}_${n}`;
}

/** Cambia el id de un item solo si es un placeholder automático y nadie lo usa todavía. */
export function renameFromLabel(def: RecipeDefinition, kind: 'input' | 'step', index: number): void {
  const item = kind === 'input' ? def.inputs[index] : def.steps[index];
  if (!item || !isAutoId(item.id) || !item.label) return;
  const base = slugId(item.label);
  if (base.length < 2 || isReferenced(def, item.id, kind === 'step' ? index : -1)) return;
  if (kind === 'input' && def.steps.some((s) => stepRefs(s).includes(item.id))) return;
  const taken = [...def.inputs.map((i) => i.id), ...def.steps.map((s) => s.id)].filter((x) => x !== item.id);
  item.id = uniqueName(base, taken);
}

export function columnNameFromHeader(header: string, taken: string[]): string {
  return uniqueName(slugId(header, 63) || 'columna', taken, 63);
}

/** ¿Algún paso/salida usa esta columna de una fuente? (heurística conservadora para no renombrar en silencio). */
export function columnUsed(def: RecipeDefinition, name: string): boolean {
  const txt = JSON.stringify([def.steps, def.outputs, def.inputs.map((i) => i.period_column)]);
  return txt.includes(`"${name}"`);
}

// ---------- reordenar ----------

/** Devuelve el mensaje de bloqueo si el nuevo orden deja a un paso usando algo que viene después; si no, null. */
export function orderError(steps: StepDef[]): string | null {
  const pos = new Map(steps.map((s, i) => [s.id, i]));
  for (const [i, s] of steps.entries()) {
    for (const r of stepRefs(s)) {
      const p = pos.get(r);
      if (p !== undefined && p >= i) {
        const dep = steps[p] as StepDef;
        return `“${stepName(s)}” usa el resultado de “${stepName(dep)}”, que tiene que ir antes.`;
      }
    }
  }
  return null;
}

// ---------- comprobaciones locales ("falta elegir"): sin valores por defecto ----------

export interface LocalIssue { step: 1 | 2 | 3 | 4; path: string; message: string }

export function stepOfPath(path: string): 1 | 2 | 3 | 4 {
  if (path.startsWith('inputs')) return 2;
  if (path.startsWith('steps') || path.startsWith('summary')) return 3;
  if (path.startsWith('outputs')) return 4;
  return 1;
}

const nm = (s: string | undefined, fb: string) => (s && s.trim() ? s : fb);

function colIssues(i: InputDef, ix: number, c: ColumnDef, cx: number, out: LocalIssue[]) {
  const p = `inputs.${ix}.columns.${cx}`;
  const src = nm(i.label, 'la fuente');
  if (!c.header?.trim() && !c.name?.trim()) out.push({ step: 2, path: `${p}.header`, message: `Falta el título de una columna de «${src}».` });
  const cn = c.header || c.name || `columna ${cx + 1}`;
  if (!c.type) out.push({ step: 2, path: `${p}.type`, message: `Falta elegir el tipo de la columna «${cn}» de «${src}».` });
  if (c.type === 'decimal') {
    if (c.scale === undefined) out.push({ step: 2, path: `${p}.scale`, message: `Falta indicar la cantidad de decimales de «${cn}».` });
    if (!c.decimal_separator) out.push({ step: 2, path: `${p}.decimal_separator`, message: `Falta elegir el separador decimal de «${cn}».` });
  }
  (c.normalize ?? []).forEach((nz, nx) => {
    const m = normalizerIssue(nz);
    if (m) out.push({ step: 2, path: `${p}.normalize.${nx}`, message: `${m} (columna «${cn}» de «${src}»)` });
  });
  if (c.type === 'date' && !(c.date_formats?.length)) out.push({ step: 2, path: `${p}.date_formats`, message: `Falta elegir el formato de fecha de «${cn}».` });
}

export function localIssues(def: RecipeDefinition): LocalIssue[] {
  const out: LocalIssue[] = [];
  if (!def.display_name || def.display_name.trim().length < 3) out.push({ step: 1, path: 'display_name', message: 'Falta el nombre del proceso (al menos 3 letras).' });
  if (!def.description?.trim()) out.push({ step: 1, path: 'description', message: 'Falta la descripción en una frase.' });
  if (!RECIPE_ID_RE.test(def.recipe_id)) out.push({ step: 1, path: 'recipe_id', message: 'El identificador tiene que empezar con letra y usar solo minúsculas, números y guion bajo (mínimo 3 caracteres).' });
  if (!def.numeric?.rounding) out.push({ step: 1, path: 'numeric.rounding', message: 'Falta elegir cómo se redondean los importes.' });

  def.inputs.forEach((i, ix) => {
    const p = `inputs.${ix}`;
    if (!i.label.trim()) out.push({ step: 2, path: `${p}.label`, message: 'Falta el nombre visible de una fuente.' });
    if (!i.help.trim()) { /* advertencia, no bloqueo */ }
    if (i.sheet === undefined || i.sheet === '') out.push({ step: 2, path: `${p}.sheet`, message: `Falta indicar la hoja de «${nm(i.label, 'la fuente')}».` });
    if (!i.header_row || i.header_row < 1) out.push({ step: 2, path: `${p}.header_row`, message: `Falta indicar en qué fila están los títulos de «${nm(i.label, 'la fuente')}».` });
    else if (!Number.isInteger(i.header_row)) out.push({ step: 2, path: `${p}.header_row`, message: 'La fila de títulos debe ser un número entero, contado desde 1.' });
    if (i.columns.length === 0) out.push({ step: 2, path: `${p}.columns`, message: `Agregá al menos una columna a «${nm(i.label, 'la fuente')}».` });
    if (i.multiple && !i.multiple.max_files) out.push({ step: 2, path: `${p}.multiple.max_files`, message: `Falta indicar la cantidad máxima de archivos de «${nm(i.label, 'la fuente')}».` });
    i.columns.forEach((c, cx) => colIssues(i, ix, c, cx, out));
  });

  const sm = schemaMap(def);
  void sm;
  def.steps.forEach((s, ix) => {
    const p = `steps.${ix}`;
    const n = stepName(s);
    const need = (cond: unknown, path: string, message: string) => { if (!cond) out.push({ step: 3, path: `${p}.${path}`, message }); };
    if (s.op === 'join') {
      const j = s as JoinDef;
      need(j.left, 'left', `Falta elegir los datos principales de «${n}».`);
      need(j.right, 'right', `Falta elegir dónde buscar los datos en «${n}».`);
      need(j.on.length > 0, 'on', `Falta elegir con qué columna se reconocen las filas en «${n}».`);
      j.on.forEach((k, kx) => {
        need(keyLeft(k), `on.${kx}.left`, `Falta elegir la columna de ${datasetLabel(def, j.left) || 'los datos principales'} en la clave ${kx + 1} de «${n}».`);
        need(keyRight(k), `on.${kx}.right`, `Falta elegir la columna de ${datasetLabel(def, j.right) || 'el otro archivo'} en la clave ${kx + 1} de «${n}».`);
        if (keyAppliesToResult(k)) need(keyCompare(k)?.length, `on.${kx}.apply_to_result`, `Elegí al menos una limpieza para aplicarla al resultado de la clave ${kx + 1} de «${n}».`);
        (keyCompare(k) ?? []).forEach((c, cx) => {
          const m = normalizerIssue(c);
          if (m) out.push({ step: 3, path: `${p}.on.${kx}.compare.${cx}`, message: `${m} (clave ${kx + 1} de «${n}»)` });
        });
      });
      need(j.how, 'how', `Falta elegir qué hacer con las filas sin pareja en “${n}”.`);
      need(j.cardinality, 'cardinality', `Falta elegir cuántas filas puede encontrar cada fila en “${n}”.`);
      need(j.on_unmatched, 'on_unmatched', `Falta elegir qué hacer cuando una fila no encuentra pareja en “${n}”.`);
      need(j.on_duplicate_key, 'on_duplicate_key', `Falta elegir qué hacer con las columnas en común repetidas en “${n}”.`);
    } else if (s.op === 'normalize') {
      const nz = s as NormalizeDef;
      need(nz.input, 'input', `Falta elegir la entrada de «${n}».`);
      need(Object.keys(nz.columns ?? {}).length > 0, 'columns', `Elegí al menos una columna para limpiar en «${n}».`);
      for (const [col, list] of Object.entries(nz.columns ?? {})) {
        if (!list.length) out.push({ step: 3, path: `${p}.columns.${col}`, message: `Agregá al menos una limpieza para «${col}» en «${n}».` });
        list.forEach((c, cx) => {
          const m = normalizerIssue(c);
          if (m) out.push({ step: 3, path: `${p}.columns.${col}.${cx}`, message: `${m} («${n}»)` });
        });
      }
      for (const [col, to] of Object.entries(nz.into ?? {})) {
        if (!/^[a-z][a-z0-9_]{0,62}$/.test(to)) out.push({ step: 3, path: `${p}.into.${col}`, message: `Falta un nombre válido para la columna nueva de «${col}» en «${n}» (minúsculas, números y guion bajo).` });
      }
    } else if (s.op === 'union') {
      need(s.inputs.length >= 2, 'inputs', `Elegí al menos dos fuentes o resultados para apilar en «${n}».`);
    } else if (s.op === 'filter') {
      need(s.input, 'input', `Falta elegir la entrada de «${n}».`);
      need(s.match, 'match', `Falta elegir si se cumplen todas las condiciones o alguna en «${n}».`);
      need(s.conditions.length > 0, 'conditions', `Agregá al menos una condición a «${n}».`);
      need(s.reason?.trim(), 'reason', `Falta el motivo del filtro en «${n}» (se informa en Inconsistencias).`);
      s.conditions.forEach((c, cx) => {
        need(c.column, `conditions.${cx}.column`, `Falta elegir la columna de una condición de «${n}».`);
        need(c.op, `conditions.${cx}.op`, `Falta elegir la condición de «${n}».`);
        if (c.value_column !== undefined) need(c.value_column, `conditions.${cx}.value_column`, `Falta elegir con qué columna se compara en «${n}».`);
      });
    } else if (s.op === 'constant') {
      need(s.input, 'input', `Falta elegir la entrada de «${n}».`);
      need(s.column, 'column', `Falta el nombre de la columna nueva en «${n}».`);
      need(s.type, 'type', `Falta elegir el tipo de la columna fija de «${n}».`);
      if (s.type === 'decimal') need(s.scale !== undefined, 'scale', `Falta elegir los decimales de «${n}».`);
      need(s.value !== undefined && s.value !== '', 'value', `Falta indicar el valor de «${n}».`);
    } else if (s.op === 'fill_null') {
      need(s.input, 'input', `Falta elegir la entrada de «${n}».`);
      need(Object.keys(s.values ?? {}).length > 0, 'values', `Elegí al menos una columna para completar en «${n}».`);
      for (const [col, v] of Object.entries(s.values ?? {})) need(v !== '', `values.${col}`, `Falta el valor para completar «${col}» en «${n}».`);
    } else if (s.op === 'deduplicate') {
      need(s.input, 'input', `Falta elegir la entrada de «${n}».`);
      need(s.keys.length > 0, 'keys', `Falta elegir qué columnas definen un duplicado en «${n}».`);
      need(s.keep, 'keep', `Falta elegir qué fila conservar en «${n}».`);
      need(s.report, 'report', `Falta elegir cómo se informan las filas descartadas en «${n}».`);
    } else if (s.op === 'aggregate') {
      need(s.input, 'input', `Falta elegir la entrada de «${n}».`);
      need(s.measures.length > 0, 'measures', `Agregá al menos una medición a «${n}».`);
      s.measures.forEach((m, mx) => {
        need(m.fn, `measures.${mx}.fn`, `Falta elegir el cálculo de una medición de «${n}».`);
        need(m.as, `measures.${mx}.as`, `Falta el nombre de la columna resultante en «${n}».`);
        if (m.fn && m.fn !== 'count') need(m.field, `measures.${mx}.field`, `Falta elegir la columna a calcular en «${n}».`);
        if (m.fn === 'mean') need(m.scale !== undefined, `measures.${mx}.scale`, `Falta elegir los decimales del promedio en «${n}».`);
      });
    } else if (s.op === 'calculate') {
      need(s.input, 'input', `Falta elegir la entrada de «${n}».`);
      need(s.column, 'column', `Falta el nombre de la columna nueva en «${n}».`);
      need(s.type, 'type', `Falta elegir si el resultado de «${n}» es un importe o un entero.`);
      if (s.type === 'decimal') need(s.scale !== undefined, 'scale', `Falta elegir los decimales del resultado de «${n}».`);
      need(s.expr, 'expr', `Falta definir la cuenta de «${n}».`);
    }
  });
  if (!def.summary.processed_input) out.push({ step: 3, path: 'summary.processed_input', message: 'Falta elegir qué fuente se cuenta como «filas procesadas».' });

  if (!def.outputs.file_basename || !/^[a-z0-9_]{3,60}$/.test(def.outputs.file_basename)) out.push({ step: 4, path: 'outputs.file_basename', message: 'Falta el nombre base del archivo (minúsculas, números y guion bajo, mínimo 3).' });
  if (def.outputs.null_label === undefined) out.push({ step: 4, path: 'outputs.null_label', message: 'Falta elegir qué mostrar en las celdas vacías.' });
  def.outputs.sheets.forEach((sh: OutputSheetDef, sx) => {
    const p = `outputs.sheets.${sx}`;
    if (!sh.sheet_name.trim()) out.push({ step: 4, path: `${p}.sheet_name`, message: 'Falta el nombre de una hoja del reporte.' });
    else if (sh.sheet_name.length > 31) out.push({ step: 4, path: `${p}.sheet_name`, message: 'Excel no admite nombres de hoja de más de 31 caracteres.' });
    if (!sh.dataset) out.push({ step: 4, path: `${p}.dataset`, message: `Falta elegir los datos de la hoja «${nm(sh.sheet_name, String(sx + 1))}».` });
    if (sh.columns.length === 0) out.push({ step: 4, path: `${p}.columns`, message: `Agregá al menos una columna a la hoja «${nm(sh.sheet_name, String(sx + 1))}».` });
    sh.columns.forEach((c, cx) => {
      (c.normalize ?? []).forEach((rule, nx) => {
        const message = normalizerIssue(rule);
        if (message) out.push({ step: 4, path: `${p}.columns.${cx}.normalize.${nx}`, message: `${message} (posprocesamiento de «${c.header}»)` });
      });
      const type = sh.dataset ? sm.get(sh.dataset)?.find((col) => col.name === c.source)?.type : undefined;
      if (c.normalize?.length && type && type !== 'string') out.push({ step: 4, path: `${p}.columns.${cx}.normalize`, message: `El posprocesamiento de «${c.header}» solo se aplica a columnas de texto o identificadores.` });
    });
  });
  return out;
}

/** Suma errores locales y del servidor (el local gana si coincide el path). */
export function mergeErrors(local: LocalIssue[], server: RecipeError[]): RecipeError[] {
  const lp = new Set(local.map((l) => l.path));
  return [
    ...local.map((l) => ({ path: l.path, code: 'LOCAL', message_es: l.message })),
    ...server.filter((e) => !lp.has(e.path)),
  ];
}

// ---------- comparación en lenguaje claro (EDIT_CONFLICT) ----------

export function diffSummary(mine: RecipeDefinition, theirs: RecipeDefinition): string[] {
  const out: string[] = [];
  const j = (v: unknown) => JSON.stringify(v);
  if (mine.display_name !== theirs.display_name || mine.description !== theirs.description || j(mine.numeric) !== j(theirs.numeric)) out.push('Cambió en Datos generales.');
  const cmp = <T extends { id: string }>(a: T[], b: T[], section: string, name: (x: T) => string) => {
    for (const x of b) {
      const y = a.find((z) => z.id === x.id);
      if (!y) out.push(`Cambió en ${section}: se agregó “${name(x)}”.`);
      else if (j(x) !== j(y)) out.push(`Cambió en ${section}: se modificó “${name(x)}”.`);
    }
    for (const y of a) if (!b.some((x) => x.id === y.id)) out.push(`Cambió en ${section}: se quitó “${name(y)}”.`);
  };
  cmp(mine.inputs, theirs.inputs, 'Fuentes', (x) => x.label || x.id);
  cmp(mine.steps, theirs.steps, 'Combinaciones', stepName);
  if (j(mine.outputs) !== j(theirs.outputs) || j(mine.summary) !== j(theirs.summary)) out.push('Cambió en Salidas.');
  return out;
}

export const STEP_TYPE_LABEL: Record<string, string> = {
  union: 'Apilar', join: 'Cruzar', filter: 'Filtrar', deduplicate: 'Quitar duplicados', aggregate: 'Resumir',
  calculate: 'Calcular', constant: 'Agregar columna fija', fill_null: 'Completar vacíos', normalize: 'Limpiar valores', select: 'Paso avanzado', rename: 'Paso avanzado', validate: 'Paso avanzado',
};

/** Incluye o quita un cruce de la lista que se informa al operador (summary.match_steps), en el orden de los pasos. */
export function setReported(d: RecipeDefinition, stepId: string, on: boolean): void {
  const cur = new Set(d.summary.match_steps ?? (d.summary.match_step ? [d.summary.match_step] : []));
  if (on) cur.add(stepId); else cur.delete(stepId);
  delete d.summary.match_step;
  const ordered = d.steps.map((s) => s.id).filter((x) => cur.has(x));
  if (ordered.length) d.summary.match_steps = ordered; else delete d.summary.match_steps;
}
export const isReported = (d: RecipeDefinition, id: string) =>
  !!(d.summary.match_steps?.includes(id) || d.summary.match_step === id);
