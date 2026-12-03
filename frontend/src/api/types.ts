// Tipos según docs/api-contract.md (v1). Se ignoran campos desconocidos.

export type Severity = 'blocking' | 'warning' | 'info';

export interface Issue {
  code: string;
  severity: Severity;
  input_id: string | null;
  step_id: string | null;
  column: string | null;
  row_ref: number | null;
  count: number | null;
  params: Record<string, unknown>;
}

export interface Sector { code: string; name: string }
export interface Period { date_from: string; date_to: string }

export interface Me {
  user_id: string;
  username: string;
  display_name: string;
  role: 'operator' | 'admin' | 'auditor';
  sector: Sector;
  permissions: string[];
  environment: string;
  dev_auth: boolean;
}

export type ExecutionStatus =
  | 'queued' | 'running' | 'succeeded' | 'succeeded_with_warnings' | 'failed' | 'expired';

export const TERMINAL_STATUSES: readonly ExecutionStatus[] = [
  'succeeded', 'succeeded_with_warnings', 'failed', 'expired',
];

export interface RecipeListItem {
  recipe_id: string;
  version: number;
  display_name: string;
  description: string;
  sector: Sector;
  functional_validation_status: string;
  input_count: number;
  last_execution: { execution_id: string; status: ExecutionStatus; finished_at: string | null } | null;
}

export interface ExpectedColumn { header: string; required: boolean; type: string }

export interface RecipeInput {
  input_id: string;
  label: string;
  help: string;
  example_filename?: string | null;
  required: boolean;
  formats: string[];
  accept: string;
  max_size_bytes: number;
  sheet_hint?: string | null;
  header_row?: number | null;
  expected_columns?: ExpectedColumn[];
  /** Entrada que acepta varios archivos (ADR-0015 §1.3). El operador los ve como «archivos». */
  multiple?: { max_files: number; source_column?: string | null } | null;
  sheet_index?: number;
}

export interface RecipeDetail {
  recipe_id: string;
  version: number;
  display_name: string;
  description: string;
  sector: Sector;
  functional_validation?: { status: string; note?: string };
  published_at?: string;
  inputs: RecipeInput[];
}

export type ValidationStatus = 'valid' | 'valid_with_warnings' | 'invalid' | 'validating';

export interface InputValidation {
  input_id: string;
  status: ValidationStatus;
  sheet_name: string | null;
  row_count: number | null;
  empty_rows_skipped?: number;
  detected_columns?: string[];
  period: Period | null;
  issues: Issue[];
}

export interface Upload {
  upload_id: string;
  recipe_id: string;
  recipe_version: number;
  input_id: string;
  original_filename: string;
  size_bytes: number;
  sha256: string;
  created_at: string;
  expires_at: string;
  upload_status?: 'active' | 'expired';
  validation: InputValidation;
}

export interface ExecutionCreateRequest {
  recipe_id: string;
  recipe_version: number;
  /** `{input_id: upload_id}` o, para entradas con varios archivos, `{input_id: [upload_id, ...]}` en orden de carga. */
  uploads: Record<string, string | string[]>;
  idempotency_key: string;
  /** `test`: ejecución de prueba de un borrador (solo administradores del sector). */
  mode?: 'run' | 'test';
}

export interface ExecutionCreated {
  execution_id: string;
  status: ExecutionStatus;
  created_at: string;
}

/** Métricas de un cruce (ADR-0015 §1.4). Cualquier cifra puede faltar: se muestra «No disponible». */
export interface JoinMetric {
  step_id: string;
  label?: string | null;
  left_rows?: number | null;
  right_rows?: number | null;
  output_rows?: number | null;
  matched?: number | null;
  unmatched_left?: number | null;
  unmatched_right?: number | null;
  null_key_rows?: number | null;
  duplicates_excluded?: number | null;
}

export interface ExecutionSummary {
  processed: number | null;
  matched: number | null;
  unmatched: number | null;
  duplicates: number | null;
  excluded: number | null;
  output_rows?: Record<string, number>;
  joins?: JoinMetric[] | null;
}

export interface Artifact {
  artifact_id: string;
  kind: 'report' | 'issues';
  filename: string;
  media_type: string;
  size_bytes: number;
}

export interface ArtifactPreview {
  artifact_id: string;
  kind: 'report' | 'issues';
  sheets: string[];
  sheet: string;
  columns: string[];
  rows: string[][];
  offset: number;
  page_size: number;
  has_more: boolean;
  truncated_columns: boolean;
  truncated_cells: boolean;
}

export interface ExecutionInput {
  input_id: string;
  label: string;
  upload_id: string;
  original_filename: string;
  size_bytes: number;
  row_count: number | null;
  /** Posición (base 1) del archivo dentro de una entrada con varios archivos. */
  position?: number;
}

export interface Execution {
  execution_id: string;
  is_test?: boolean;
  recipe: { recipe_id: string; version: number; display_name: string; functional_validation_status?: string };
  status: ExecutionStatus;
  requested_by: { user_id: string; display_name: string };
  sector: Sector;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  expires_at: string | null;
  period: Period | null;
  inputs: ExecutionInput[];
  summary: ExecutionSummary | null;
  issues: Issue[];
  artifacts: Artifact[];
}

export interface ExecutionListItem {
  execution_id: string;
  recipe_id: string;
  recipe_version: number;
  display_name: string;
  status: ExecutionStatus;
  requested_by: { user_id: string; display_name: string };
  created_at: string;
  finished_at: string | null;
  period: Period | null;
  can_download: boolean;
}

export interface ExecutionList { items: ExecutionListItem[]; next_cursor: string | null }

/** Detalle de error: `field`/`code` (API general), `path`/`message_es` (errores de receta) y extras por código. */
export interface ApiErrorDetail {
  field?: string;
  code?: string;
  path?: string;
  message_es?: string;
  [extra: string]: unknown;
}

export interface ApiErrorBody {
  error: { code: string; message?: string; details?: ApiErrorDetail[]; correlation_id?: string };
}

// ADR-0017: el permiso lo decide el backend; la UI solo muestra u oculta.
export const canAuthor = (me: { permissions: string[] }): boolean => me.permissions.includes('recipes:admin');
