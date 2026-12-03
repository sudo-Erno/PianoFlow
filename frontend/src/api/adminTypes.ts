// Contrato de administración de recetas (ADR-0015 §2 y §5). Solo rol admin.
import type { RecipeDefinition } from './recipeDefinition';
import type { ExecutionStatus, RecipeInput, Sector } from './types';

export type VersionStatus = 'draft' | 'published' | 'retired' | 'discarded';

export interface UserRef { user_id: string; display_name: string }

export interface AdminVersionSummary {
  version: number;
  status: VersionStatus;
  source: 'seed' | 'admin';
  display_name: string;
  definition_sha256: string;
  created_by: UserRef | null;
  created_at: string | null;
  updated_at: string | null;
  published_at: string | null;
  published_by: UserRef | null;
}

export interface AdminRecipe {
  recipe_id: string;
  display_name: string;
  sector: Sector;
  versions: AdminVersionSummary[];
}

/** `path`: texto con puntos e índices desde 0 (ej. `steps.2.on.0`). `message_es` ya viene en español. */
export interface RecipeError { path: string; code: string; message_es: string }
export interface ValidationResult { valid: boolean; errors: RecipeError[] }

/** Muestra temporal: no se guarda en la definición de receta. */
export interface ExcelInspection {
  filename: string;
  sheets: { name: string; index: number; hidden: boolean }[];
  sheet: string | null;
  header_row: number | null;
  columns: { header: string; letter: string; selectable: boolean; reason: 'duplicate' | 'invalid' | null; sample: string[] }[];
  blank_headers: string[];
}

export interface AdminVersionView extends AdminVersionSummary {
  recipe_id: string;
  definition: RecipeDefinition;
  validation: ValidationResult;
  last_test: {
    execution_id: string;
    status: ExecutionStatus;
    finished_at: string | null;
    matches_current_definition: boolean;
  } | null;
  can_publish: boolean;
  /** Entradas como las ve el operador (null si la definición es inválida). */
  inputs: RecipeInput[] | null;
}
