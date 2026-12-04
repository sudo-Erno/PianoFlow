// Definición de receta (docs/recipe-spec.md, schema_version 1.0 + ADR-0015: union, multiple, label, match_steps).
// Es el modelo interno del asistente. Los campos con política de negocio (cómo cruzar, redondeo, duplicados…)
// son opcionales en el tipo porque el administrador tiene que elegirlos: no existen valores por defecto.

export type ColType = 'string' | 'integer' | 'decimal' | 'date';
/** Limpiezas sin parámetros (ADR-0016 §2): se escriben como texto. */
export type SimpleNormalizerFn =
  | 'trim' | 'collapse_whitespace' | 'remove_spaces' | 'upper' | 'lower' | 'capitalize' | 'strip_accents'
  | 'strip_leading_zeros' | 'digits_only' | 'alnum_only' | 'empty_as_null';
/** Limpiezas con parámetros: se escriben como objeto {fn, ...}. */
export type ParamNormalizer =
  | { fn: 'remove_chars'; chars: string }
  | { fn: 'replace'; find: string; with: string }
  | { fn: 'pad_left'; length: number; char?: string }
  | { fn: 'keep_left'; length: number }
  | { fn: 'keep_right'; length: number };
/** Un string, o un objeto con `fn` (las sin parámetros también pueden venir como {fn}). */
export type Normalizer = SimpleNormalizerFn | ParamNormalizer | { fn: SimpleNormalizerFn };
export type DateFormat = '%d/%m/%Y' | '%Y-%m-%d' | '%d-%m-%Y' | '%d.%m.%Y' | '%Y%m%d';
export type NumberFormat = '0' | '#,##0' | '#,##0.00' | '0.00' | '0.00%' | 'dd/mm/yyyy' | '@';

export interface ColumnDef {
  name: string;
  header?: string;
  type?: ColType;
  required: boolean;
  allow_null?: boolean;
  on_invalid?: 'blocking' | 'warning';
  normalize?: Normalizer[];
  scale?: number;
  decimal_separator?: ',' | '.';
  thousands_separator?: '.' | ',' | '';
  date_formats?: DateFormat[];
}

export interface InputDef {
  id: string;
  label: string;
  help: string;
  example_filename?: string;
  required: boolean;
  formats: ['xlsx'];
  sheet?: string | number;
  header_row?: number;
  period_column?: string;
  columns: ColumnDef[];
  multiple?: { max_files?: number; source_column?: string } | null;
}

export interface StepBase { id: string; label?: string; description?: string }

/** `"col"` (misma columna en ambos lados) o un par de columnas; `compare` limpia solo para comparar (ADR-0016 §1). */
export type JoinKey = string | { left: string; right: string; compare?: Normalizer[]; apply_to_result?: boolean };

export interface JoinDef extends StepBase {
  op: 'join';
  left?: string;
  right?: string;
  on: JoinKey[];
  how?: 'inner' | 'left';
  cardinality?: '1:1' | '1:N' | 'N:1';
  on_unmatched?: 'report' | 'error';
  on_duplicate_key?: 'report' | 'error';
  right_columns?: string[];
}
export interface UnionDef extends StepBase { op: 'union'; inputs: string[]; source_column?: string }

export type ConditionOp = 'eq' | 'ne' | 'gt' | 'gte' | 'lt' | 'lte' | 'in' | 'not_null' | 'is_null';
export interface ConditionDef { column?: string; op?: ConditionOp; value?: string | number; values?: (string | number)[]; value_column?: string }
export interface FilterDef extends StepBase {
  op: 'filter';
  input?: string;
  match?: 'all' | 'any';
  conditions: ConditionDef[];
  reason?: string;
}
export interface DedupDef extends StepBase {
  op: 'deduplicate';
  input?: string;
  keys: string[];
  keep?: 'first' | 'none';
  report?: 'warning' | 'info';
}
export interface MeasureDef { fn?: 'sum' | 'count' | 'min' | 'max' | 'mean'; field?: string; as: string; scale?: number }
export interface AggregateDef extends StepBase {
  op: 'aggregate';
  input?: string;
  group_by: string[];
  measures: MeasureDef[];
}
export type Operand = { column: string } | { value: string } | Expr;
export type Expr =
  | { op: 'add' | 'sub' | 'mul' | 'div'; args: Operand[] }
  | { op: 'round'; decimals: number; mode?: 'half_up' | 'half_even'; args: Operand[] };
export interface CalculateDef extends StepBase {
  op: 'calculate';
  input?: string;
  column: string;
  type?: 'decimal' | 'integer';
  scale?: number;
  replace?: boolean;
  expr?: Expr;
}
export interface NormalizeDef extends StepBase {
  op: 'normalize';
  input?: string;
  columns: Record<string, Normalizer[]>;
  into?: Record<string, string>;
}
export interface ConstantDef extends StepBase {
  op: 'constant';
  input?: string;
  column: string;
  type?: ColType;
  scale?: number;
  value?: string | number;
}
export interface FillNullDef extends StepBase {
  op: 'fill_null';
  input?: string;
  values: Record<string, string | number>;
}
/** Operaciones que el asistente no edita (select, rename, validate): se conservan tal cual. */
export interface OtherStepDef extends StepBase {
  op: 'select' | 'rename' | 'validate';
  input?: string;
  [extra: string]: unknown;
}

export type StepDef = JoinDef | UnionDef | FilterDef | DedupDef | AggregateDef | CalculateDef | NormalizeDef | ConstantDef | FillNullDef | OtherStepDef;

export interface OutputColumnDef { source: string; header: string; number_format?: NumberFormat; normalize?: Normalizer[] }
export interface OutputSheetDef { dataset?: string; sheet_name: string; columns: OutputColumnDef[]; sort_by?: string[] }
export interface OutputsDef { file_basename?: string; null_label?: string; sheets: OutputSheetDef[] }

export interface RecipeDefinition {
  schema_version: '1.0';
  recipe_id: string;
  version: number;
  display_name: string;
  description: string;
  sector?: string;
  functional_validation: { status: 'pending' | 'approved'; note: string };
  numeric?: { rounding?: 'half_up' | 'half_even' };
  limits?: { max_rows?: number };
  inputs: InputDef[];
  steps: StepDef[];
  outputs: OutputsDef;
  summary: { processed_input?: string; match_step?: string; match_steps?: string[] };
}
