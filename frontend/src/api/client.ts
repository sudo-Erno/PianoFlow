import { clearAllDrafts } from '../lib/drafts';
import type {
  Artifact, Execution, ExecutionCreateRequest, ExecutionCreated, ExecutionList,
  Me, RecipeDetail, RecipeListItem, Upload, ApiErrorBody, ApiErrorDetail, ArtifactPreview,
} from './types';
import type { RecipeDefinition } from './recipeDefinition';
import type { AdminRecipe, AdminVersionView, ExcelInspection, ValidationResult } from './adminTypes';

const BASE = '/api/v1';

/** Error de API con códigos del catálogo ADR-0013. Nunca lleva texto técnico para mostrar. */
export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly details: ApiErrorDetail[];
  readonly supportRef: string | undefined;
  constructor(code: string, status = 0, details: ApiErrorDetail[] = [], supportRef?: string) {
    super(code);
    this.name = 'ApiError';
    this.code = code;
    this.status = status;
    this.details = details;
    this.supportRef = supportRef;
  }
}

function authHeaders(): Record<string, string> {
  // Solo desarrollo (ADR-0005): en el build de producción las constantes de import.meta.env
  // se reemplazan y esta rama se elimina (verificado por `npm run check:prod-bundle`).
  if (import.meta.env.DEV || import.meta.env.VITE_DEV_AUTH === 'true') {
    const devUser = import.meta.env.VITE_DEV_USER;
    if (devUser) return { 'X-Dev-User': devUser };
  }
  return {};
}

async function send(path: string, init: RequestInit = {}): Promise<Response> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { Accept: 'application/json', ...authHeaders(), ...(init.headers as Record<string, string> | undefined) },
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') throw e;
    throw new ApiError('NETWORK_ERROR');
  }
  if (res.ok) return res;
  let body: Partial<ApiErrorBody> | null = null;
  try {
    body = (await res.json()) as Partial<ApiErrorBody>;
  } catch {
    body = null;
  }
  const ref = body?.error?.correlation_id ?? res.headers.get('X-Correlation-ID') ?? undefined;
  if (res.status === 401) {
    clearAllDrafts();
    throw new ApiError('SESSION_EXPIRED', 401, [], ref);
  }
  const code = body?.error?.code ?? (res.status >= 500 ? 'INTERNAL_ERROR' : 'UNKNOWN_ERROR');
  throw new ApiError(code, res.status, body?.error?.details ?? [], ref);
}

async function json<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await send(path, init);
  try {
    return (await res.json()) as T;
  } catch {
    throw new ApiError('UNKNOWN_ERROR', res.status);
  }
}

function jsonBody(method: string, body: unknown, headers: Record<string, string> = {}): RequestInit {
  return { method, headers: { 'Content-Type': 'application/json', ...headers }, body: JSON.stringify(body) };
}

export const api = {
  getMe: (signal?: AbortSignal) => json<Me>('/me', { signal }),

  listRecipes: (signal?: AbortSignal) =>
    json<{ items: RecipeListItem[] }>('/recipes', { signal }).then((r) => r.items),

  getRecipe: (recipeId: string, signal?: AbortSignal) =>
    json<RecipeDetail>(`/recipes/${encodeURIComponent(recipeId)}`, { signal }),

  async uploadFile(recipeId: string, recipeVersion: number, inputId: string, file: File, signal?: AbortSignal, mode?: 'test'): Promise<Upload> {
    const form = new FormData();
    if (mode) form.append('mode', mode);
    form.append('recipe_id', recipeId);
    form.append('recipe_version', String(recipeVersion));
    form.append('input_id', inputId);
    form.append('file', file, file.name);
    try {
      return await json<Upload>('/uploads', { method: 'POST', body: form, signal });
    } catch (e) {
      if (e instanceof ApiError && e.code === 'NETWORK_ERROR') throw new ApiError('UPLOAD_FAILED');
      throw e;
    }
  },

  getUpload: (uploadId: string, signal?: AbortSignal) =>
    json<Upload>(`/uploads/${encodeURIComponent(uploadId)}`, { signal }),

  createExecution: (req: ExecutionCreateRequest) =>
    json<ExecutionCreated>('/executions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(req),
    }),

  getExecution: (id: string, signal?: AbortSignal) =>
    json<Execution>(`/executions/${encodeURIComponent(id)}`, { signal }),

  previewArtifact: (executionId: string, artifactId: string, params: { sheet?: string; offset?: number; pageSize?: number } = {}, signal?: AbortSignal) => {
    const qs = new URLSearchParams({ offset: String(params.offset ?? 0), page_size: String(params.pageSize ?? 50) });
    if (params.sheet !== undefined) qs.set('sheet', params.sheet);
    return json<ArtifactPreview>(`/executions/${encodeURIComponent(executionId)}/artifacts/${encodeURIComponent(artifactId)}/preview?${qs}`, { signal });
  },

  listExecutions: (params: { status?: string; cursor?: string | null; pageSize?: number } = {}, signal?: AbortSignal) => {
    const qs = new URLSearchParams();
    if (params.status) qs.set('status', params.status);
    if (params.cursor) qs.set('cursor', params.cursor);
    qs.set('page_size', String(params.pageSize ?? 20));
    return json<ExecutionList>(`/executions?${qs.toString()}`, { signal });
  },

  admin: {
    inspectExcel: (file: File, sheet?: string, headerRow?: number, signal?: AbortSignal) => {
      const form = new FormData();
      form.append('file', file, file.name);
      if (sheet !== undefined) form.append('sheet', sheet);
      if (headerRow !== undefined) form.append('header_row', String(headerRow));
      return json<ExcelInspection>('/admin/recipes/inspect-excel', { method: 'POST', body: form, signal });
    },

    listRecipes: (signal?: AbortSignal) => json<{ items: AdminRecipe[] }>('/admin/recipes', { signal }).then((r) => r.items),

    getVersion: (recipeId: string, version: number, signal?: AbortSignal) =>
      json<AdminVersionView>(`/admin/recipes/${encodeURIComponent(recipeId)}/versions/${version}`, { signal }),

    createRecipe: (definition: RecipeDefinition) =>
      json<AdminVersionView>('/admin/recipes', jsonBody('POST', { definition })),

    /** Guardado con control optimista: `If-Match` lleva el `definition_sha256` que se editó. */
    updateDraft: (recipeId: string, version: number, definition: RecipeDefinition, sha256: string) =>
      json<AdminVersionView>(
        `/admin/recipes/${encodeURIComponent(recipeId)}/versions/${version}`,
        jsonBody('PUT', { definition }, { 'If-Match': sha256 }),
      ),

    validate: (definition: RecipeDefinition, signal?: AbortSignal) =>
      json<ValidationResult>('/admin/recipes/validate', { ...jsonBody('POST', { definition }), signal }),

    newVersion: (recipeId: string, fromVersion?: number) =>
      json<AdminVersionView>(
        `/admin/recipes/${encodeURIComponent(recipeId)}/versions`,
        jsonBody('POST', fromVersion ? { from_version: fromVersion } : {}),
      ),

    async discardDraft(recipeId: string, version: number): Promise<void> {
      await send(`/admin/recipes/${encodeURIComponent(recipeId)}/versions/${version}`, { method: 'DELETE' });
    },

    publish: (recipeId: string, version: number) =>
      json<AdminVersionView>(`/admin/recipes/${encodeURIComponent(recipeId)}/versions/${version}/publish`, { method: 'POST' }),

    retire: (recipeId: string, version: number) =>
      json<AdminVersionView>(`/admin/recipes/${encodeURIComponent(recipeId)}/versions/${version}/retire`, { method: 'POST' }),
  },

  /** Descarga autenticada: devuelve el binario; el nombre lo define el backend (Content-Disposition) o el artefacto. */
  async downloadArtifact(executionId: string, artifact: Artifact): Promise<void> {
    const res = await send(
      `/executions/${encodeURIComponent(executionId)}/artifacts/${encodeURIComponent(artifact.artifact_id)}`,
      { headers: { Accept: artifact.media_type } },
    );
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    try {
      const a = document.createElement('a');
      a.href = url;
      a.download = artifact.filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
    } finally {
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
    }
  },
};
