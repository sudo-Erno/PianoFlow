// Catálogo de textos es-AR para operadores (ADR-0013). Todo código sin texto cae en UNKNOWN_ERROR.
// Nunca se muestra texto que provenga del backend. Los params no contienen valores de celdas.
import type { Issue } from '../api/types';

export type MessageParams = Record<string, unknown>;
type Template = (p: P) => string;

/** Parámetros ya normalizados para interpolar. */
interface P {
  file?: string;
  source?: string;
  sheet?: string;
  column?: string;
  columns: string[];
  count: number;
  rows: number[];
  rowRef?: number;
  expected?: string;
  maxMb?: number;
  supportRef?: string;
  date?: string;
  artifact?: string;
  max?: number;
  excess?: number;
  recipeId?: string;
  name?: string;
  author?: string;
  time?: string;
  version?: number;
  reason?: string;
  state?: string;
  phase?: string;
}

export const ENGINE_CODES = [
  'FILE_NOT_XLSX', 'FILE_TOO_LARGE', 'FILE_CORRUPT', 'FILE_HAS_MACROS', 'TOO_MANY_SHEETS', 'TOO_MANY_ROWS', 'TOO_MANY_FILES',
  'SHEET_NOT_FOUND', 'HEADER_NOT_FOUND', 'MISSING_COLUMNS', 'EMPTY_FILE', 'INVALID_VALUES', 'EMPTY_KEY_VALUES',
  'DUPLICATE_KEYS', 'UNMATCHED_ROWS', 'CARDINALITY_VIOLATION', 'ROWS_EXCLUDED', 'CONTROL_MISMATCH', 'INPUT_MISSING',
] as const;

export const API_CODES = [
  'JOB_FAILED', 'EXECUTION_EXPIRED', 'UPLOAD_EXPIRED', 'UPLOAD_INVALID', 'UPLOAD_NOT_FOUND', 'RECIPE_NOT_FOUND',
  'RECIPE_VERSION_MISMATCH', 'RECIPE_INVALID', 'RECIPE_VERSION_IMMUTABLE', 'EXECUTION_NOT_FOUND', 'ARTIFACT_NOT_FOUND',
  'IDEMPOTENCY_CONFLICT', 'TOO_MANY_ACTIVE_EXECUTIONS', 'TOO_MANY_ACTIVE_UPLOADS', 'RECIPE_ID_TAKEN', 'EDIT_CONFLICT', 'DRAFT_EXISTS', 'PUBLISH_REQUIREMENTS_NOT_MET', 'TEST_IN_PROGRESS', 'QUEUE_UNAVAILABLE', 'VALIDATION_ERROR', 'BAD_REQUEST',
  'INTERNAL_ERROR', 'NOT_AUTHORIZED', 'PREVIEW_UNAVAILABLE',
] as const;

export const CLIENT_CODES = [
  'NETWORK_ERROR', 'SESSION_EXPIRED', 'UPLOAD_FAILED', 'DUPLICATE_SUBMISSION', 'UNKNOWN_ERROR',
] as const;

/** Códigos adicionales del contrato HTTP que se mapean a textos existentes. */
const ALIASES: Record<string, string> = {
  UNAUTHENTICATED: 'SESSION_EXPIRED',
  FORBIDDEN: 'NOT_AUTHORIZED',
  REQUIRED_SOURCE_MISSING: 'INPUT_MISSING',
  ARTIFACT_NOT_AVAILABLE: 'ARTIFACT_NOT_FOUND',
};

const MAX_LISTED = 5;

const q = (s: string) => `“${s}”`;
const plural = (n: number, one: string, many: string) => (n === 1 ? one : many);
const nf = new Intl.NumberFormat('es-AR');
export const formatNumber = (n: number) => nf.format(n);

function listQuoted(items: string[]): string {
  const shown = items.slice(0, MAX_LISTED).map(q);
  const more = items.length - shown.length;
  const base =
    shown.length <= 1 ? (shown[0] ?? '') : `${shown.slice(0, -1).join(', ')} y ${shown[shown.length - 1]}`;
  return more > 0 ? `${base} y ${more} más` : base;
}

function rowsText(p: P): string {
  if (p.rows.length > 0) {
    const shown = p.rows.slice(0, MAX_LISTED);
    const more = p.rows.length - shown.length;
    const label = plural(p.rows.length, 'fila', 'filas');
    return ` (${label} ${shown.join(', ')}${more > 0 ? ` y ${more} más` : ''})`;
  }
  if (p.rowRef !== undefined) {
    return p.count > 1 ? ` (la primera, en la fila ${p.rowRef})` : ` (fila ${p.rowRef})`;
  }
  return '';
}

const inFile = (p: P) => (p.file ? ` del archivo ${q(p.file)}` : '');
const inSheet = (p: P) => (p.sheet ? ` de la hoja ${q(p.sheet)}` : '');
const theFile = (p: P) => (p.file ? `El archivo ${q(p.file)}` : 'El archivo');
const inSource = (p: P) => (p.source ? ` en «${p.source}»` : '');
const supportRef = (p: P) => (p.supportRef ? ` con el código ${p.supportRef}` : '');
const colText = (p: P) => (p.column ? ` en la columna ${q(p.column)}` : '');
const nRows = (n: number) => `${formatNumber(n)} ${plural(n, 'registro', 'registros')}`;

const TEMPLATES: Record<string, Template> = {
  PREVIEW_UNAVAILABLE: () => 'No pudimos abrir la vista previa. Reintentá; si el problema sigue, avisá a soporte.',
  // Motor
  FILE_NOT_XLSX: (p) =>
    `${theFile(p)} no es un Excel .xlsx. Guardalo como «Libro de Excel (.xlsx)» o volvé a exportarlo desde el sistema y cargalo de nuevo${inSource(p)}.`,
  FILE_TOO_LARGE: (p) =>
    `${theFile(p)} pesa más de ${p.maxMb ?? 'lo permitido'}${p.maxMb ? ' MB' : ''} y no se puede cargar. Revisá que sea la exportación correcta; si lo es, avisá a soporte.`,
  FILE_CORRUPT: (p) =>
    `No pudimos abrir ${p.file ? q(p.file) : 'el archivo'}: parece dañado o protegido con contraseña. Volvé a exportarlo o quitale la contraseña y cargalo de nuevo.`,
  FILE_HAS_MACROS: (p) =>
    `${p.file ? q(p.file) : 'El archivo'} contiene macros, que PianoFlow no admite. Guardalo como .xlsx sin macros y cargalo de nuevo.`,
  TOO_MANY_SHEETS: (p) =>
    `${theFile(p)} tiene más hojas de las que se pueden procesar. Revisá que sea la exportación correcta y quitá las hojas que sobren.`,
  TOO_MANY_ROWS: (p) =>
    `${theFile(p)} tiene más filas de las que se pueden procesar. Revisá que sea la exportación correcta; si lo es, avisá a soporte.`,
  TOO_MANY_COLUMNS: () =>
    'La hoja supera el máximo de 200 columnas. Revisá que la fila de títulos y el archivo sean los correctos.',
  SHEET_NOT_FOUND: (p) =>
    `No encontramos la hoja ${p.sheet ? q(p.sheet) : 'esperada'}${inFile(p)}. Revisá que sea la exportación correcta y que no hayas cambiado el nombre de la hoja.`,
  HEADER_NOT_FOUND: (p) =>
    `No encontramos los encabezados esperados${p.sheet ? ` en la hoja ${q(p.sheet)}` : ''}${inFile(p)}. Revisá que el archivo no tenga filas agregadas o movidas arriba de la tabla.`,
  MISSING_COLUMNS: (p) => {
    const cols = p.columns.length ? p.columns : p.column ? [p.column] : [];
    const lead =
      cols.length === 0
        ? 'Faltan columnas'
        : cols.length === 1
          ? `Falta la columna ${q(cols[0] as string)}`
          : `Faltan las columnas ${listQuoted(cols)}`;
    return `${lead}${inSheet(p)}${inFile(p)}. Revisá que hayas elegido la exportación correcta.`;
  },
  TOO_MANY_FILES: (p) => {
    const max = p.max ?? 0;
    const count = p.count > 1 || !max ? p.count : max + 1;
    return `Cargaste ${formatNumber(count)} archivos en ${p.source ? `«${p.source}»` : 'una fuente'} y el máximo es ${formatNumber(max)}. Quitá ${formatNumber(p.excess ?? Math.max(1, count - max))} para continuar.`;
  },
  EMPTY_FILE: (p) =>
    `${p.sheet ? `La hoja ${q(p.sheet)}` : 'El archivo'}${inFile(p)} no tiene datos para procesar. Cargá un archivo con registros.`,
  INVALID_VALUES: (p) => p.phase === 'output' && p.reason === 'emptied_by_normalize'
    ? `El posprocesamiento dejó ${plural(p.count, '1 celda vacía', `${formatNumber(p.count)} celdas vacías`)}${colText(p)}${inSheet(p)}. Revisá las reglas de esa columna en Salidas y volvé a probar la receta.`
    : `Hay ${plural(p.count, '1 valor no válido', `${formatNumber(p.count)} valores no válidos`)}${colText(p)}${inSheet(p)}${inFile(p)}${rowsText(p)}.${p.expected ? ` Se esperaba ${p.expected}.` : ''} Corregí el archivo de origen y volvé a cargarlo, o procesá y revisá «Inconsistencias».`,
  EMPTY_KEY_VALUES: (p) =>
    `Hay ${plural(p.count, '1 fila', `${formatNumber(p.count)} filas`)} con ${p.column ? `la columna ${q(p.column)}` : 'un dato clave'} vacío${inSheet(p)}${inFile(p)}${rowsText(p)}. Van a figurar en «Inconsistencias».`,
  DUPLICATE_KEYS: (p) =>
    `Hay ${plural(p.count, '1 registro repetido', `${formatNumber(p.count)} registros repetidos`)}${colText(p)}${inSheet(p)}${inFile(p)}${rowsText(p)}. Quedan marcados en «Inconsistencias»; revisalos antes de usar el reporte.`,
  UNMATCHED_ROWS: (p) =>
    `Se ${plural(p.count, 'encontró', 'encontraron')} ${nRows(p.count)} sin coincidencia en el otro archivo. Descargá «Inconsistencias» para revisarlos. Sin coincidencia no significa que estén bien.`,
  CARDINALITY_VIOLATION: (p) =>
    `Hay ${nRows(p.count)} que se repiten donde se esperaba una única coincidencia. Descargá «Inconsistencias» para revisarlos antes de usar el reporte.`,
  ROWS_EXCLUDED: (p) =>
    `Se ${plural(p.count, 'excluyó', 'excluyeron')} ${nRows(p.count)} del reporte. Descargá «Inconsistencias» para ver cuáles son y por qué.`,
  CONTROL_MISMATCH: () =>
    'Un control de verificación no coincidió. Revisá las inconsistencias y los archivos de origen antes de usar el reporte.',
  INPUT_MISSING: (p) => `Falta cargar ${p.source ? `«${p.source}»` : 'un archivo obligatorio'}. Cargalo para poder continuar.`,

  // API
  JOB_FAILED: (p) =>
    `No pudimos terminar el procesamiento. No se generó el reporte final. Podés reintentar; tus archivos siguen cargados. Si vuelve a pasar, avisá a soporte${supportRef(p)}.`,
  EXECUTION_EXPIRED: (p) =>
    `Esta ejecución venció${p.date ? ` el ${p.date}` : ''} y los archivos ya no están disponibles. Ejecutá el proceso nuevamente.`,
  UPLOAD_EXPIRED: (p) =>
    `${p.file ? `El archivo ${q(p.file)}` : 'Un archivo cargado'} venció y ya no está disponible. Volvé a cargarlo; los demás archivos se conservan.`,
  UPLOAD_INVALID: (p) =>
    `${p.file ? `El archivo ${q(p.file)}` : 'Un archivo cargado'} tiene problemas que impiden procesarlo. Reemplazalo por la exportación correcta.`,
  UPLOAD_NOT_FOUND: () => 'No encontramos el archivo cargado. Volvé a cargarlo para continuar.',
  RECIPE_NOT_FOUND: () => 'No encontramos ese proceso o no está habilitado para vos. Volvé a Procesos y elegí uno de la lista.',
  RECIPE_VERSION_MISMATCH: () =>
    'Este proceso se actualizó mientras trabajabas. Volvé a Procesos, iniciá de nuevo y cargá los archivos otra vez.',
  RECIPE_INVALID: () => 'La configuración del proceso no es válida. Avisá a soporte.',
  RECIPE_VERSION_IMMUTABLE: (p) =>
    `Esta versión ya está ${p.state ?? 'publicada'} y no se puede modificar. Creá una nueva versión para hacer cambios.`,
  RECIPE_ID_TAKEN: (p) =>
    `Ya existe un proceso con el identificador ${p.recipeId ? q(p.recipeId) : 'elegido'}. Elegí otro (por ejemplo, agregando el sector o el año).`,
  EDIT_CONFLICT: (p) =>
    `Alguien más modificó este borrador mientras lo editabas${p.author || p.time ? ` (${[p.author, p.time ? `a las ${p.time}` : ''].filter(Boolean).join(' ')})` : ''}. Para no pisar su trabajo, no guardamos tus cambios.`,
  DRAFT_EXISTS: (p) =>
    `${p.name ? q(p.name) : 'Este proceso'} ya tiene un borrador${p.version ? ` (v${p.version}${p.author ? `, de ${p.author}` : ''})` : ''}. Solo puede haber un borrador por proceso. Seguí con ese o descartalo para empezar de nuevo.`,
  TEST_IN_PROGRESS: () => 'Hay una prueba en curso de este borrador. Esperá a que termine para descartarlo.',
  PUBLISH_REQUIREMENTS_NOT_MET: (p) => `Todavía no se puede publicar: ${p.reason ?? 'faltan requisitos'}.`,
  EXECUTION_NOT_FOUND: () => 'No encontramos esa ejecución. Buscala en el Historial.',
  ARTIFACT_NOT_FOUND: (p) =>
    `La descarga${p.artifact ? ` «${p.artifact}»` : ''} no está disponible. Probá actualizar la pantalla o ejecutar de nuevo.`,
  IDEMPOTENCY_CONFLICT: () =>
    'Ya existe un envío con otros archivos para esta misma acción. Volvé a cargar los archivos e iniciá el proceso de nuevo.',
  TOO_MANY_ACTIVE_EXECUTIONS: () =>
    'Ya tenés varias ejecuciones en curso. Esperá a que termine alguna (podés verlas en el Historial) y volvé a intentar.',
  TOO_MANY_ACTIVE_UPLOADS: () =>
    'Tenés muchos archivos cargados sin procesar. Terminá o descartá alguna carga pendiente y volvé a intentar en unos minutos.',
  QUEUE_UNAVAILABLE: (p) =>
    `No pudimos iniciar el procesamiento en este momento. Tus archivos siguen cargados: reintentá en unos minutos. Si sigue pasando, avisá a soporte${supportRef(p)}.`,
  VALIDATION_ERROR: () => 'Alguno de los datos enviados no es válido. Revisá los archivos cargados y volvé a intentar.',
  BAD_REQUEST: () => 'No pudimos entender la solicitud. Probá de nuevo; si sigue pasando, avisá a soporte.',
  INTERNAL_ERROR: (p) =>
    `Algo salió mal de nuestro lado. Probá de nuevo; si sigue pasando, avisá a soporte${supportRef(p)}.`,
  NOT_AUTHORIZED: () => 'No tenés permiso para este proceso. Pedí acceso a tu responsable de sector.',

  // Cliente
  NETWORK_ERROR: () => 'No hay conexión con PianoFlow. Revisá tu red y reintentá; no se perdió lo que ya cargaste.',
  SESSION_EXPIRED: () => 'Tu sesión venció. Volvé a ingresar; los archivos cargados se conservan por un tiempo limitado.',
  UPLOAD_FAILED: (p) =>
    `No se pudo subir ${p.file ? q(p.file) : 'el archivo'} (se cortó la conexión). Volvé a intentarlo; los otros archivos no se perdieron.`,
  DUPLICATE_SUBMISSION: () => 'Esta ejecución ya se envió. La estamos mostrando para que no se procese dos veces.',
  UNKNOWN_ERROR: (p) =>
    `Algo salió mal. Probá de nuevo; si sigue pasando, avisá a soporte${supportRef(p)}.`,
};

/** Todos los códigos con texto propio (más los alias aceptados). */
export const KNOWN_CODES: readonly string[] = Object.keys(TEMPLATES);

const EXPECTED_TYPES: Record<string, string> = {
  string: 'texto', decimal: 'un número', integer: 'un número entero', date: 'una fecha', boolean: 'sí o no',
};

function str(v: unknown): string | undefined {
  return typeof v === 'string' && v.length > 0 ? v : undefined;
}
function num(v: unknown): number | undefined {
  return typeof v === 'number' && Number.isFinite(v) ? v : undefined;
}
function strList(v: unknown): string[] {
  return Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : [];
}

function normalize(params: MessageParams, supportRefValue?: string): P {
  const expectedRaw = str(params.expected) ?? str(params.expected_type);
  const rows = Array.isArray(params.rows) ? params.rows.filter((x): x is number => typeof x === 'number') : [];
  const rowRef = num(params.row_ref);
  const maxBytes = num(params.max_bytes);
  return {
    file: str(params.file),
    source: str(params.source),
    sheet: str(params.sheet),
    column: str(params.column),
    columns: strList(params.columns),
    count: num(params.count) ?? num(params.actual) ?? 1,
    rows,
    rowRef,
    expected: expectedRaw ? (EXPECTED_TYPES[expectedRaw] ?? expectedRaw) : undefined,
    maxMb: num(params.max_mb) ?? (maxBytes ? Math.round(maxBytes / 1048576) : undefined),
    supportRef: str(params.support_ref) ?? supportRefValue,
    date: str(params.date),
    artifact: str(params.artifact),
    max: num(params.max) ?? num(params.max_files) ?? num(params.limit),
    excess: num(params.excess),
    recipeId: str(params.recipe_id),
    name: str(params.name),
    author: str(params.author),
    time: str(params.time),
    version: num(params.version),
    reason: str(params.reason),
    state: str(params.state),
    phase: str(params.phase),
  };
}

/** Texto para un código. Código desconocido → UNKNOWN_ERROR (con support_ref si existe). */
export function getMessage(code: string, params: MessageParams = {}, opts: { supportRef?: string } = {}): string {
  const canonical = ALIASES[code] ?? code;
  const tpl = TEMPLATES[canonical] ?? TEMPLATES.UNKNOWN_ERROR!;
  return tpl(normalize(params, opts.supportRef));
}

export interface IssueContext { file?: string; source?: string; sheet?: string }

/** Texto de un issue del motor. `ctx` aporta archivo/fuente/hoja que el issue no trae. */
export function issueMessage(issue: Issue, ctx: IssueContext = {}): string {
  const params: MessageParams = {
    ...ctx,
    column: issue.column ?? undefined,
    count: issue.count ?? undefined,
    row_ref: issue.row_ref ?? undefined,
    ...issue.params,
  };
  return getMessage(issue.code, params);
}

/** Texto para cualquier error capturado (ApiError u otro). */
export function errorMessage(err: unknown, ctx: MessageParams = {}): string {
  const code = typeof err === 'object' && err !== null && 'code' in err ? String((err as { code: unknown }).code) : 'UNKNOWN_ERROR';
  const ref = typeof err === 'object' && err !== null && 'supportRef' in err ? (err as { supportRef?: string }).supportRef : undefined;
  return getMessage(code, ctx, { supportRef: ref });
}
