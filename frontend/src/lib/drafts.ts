// Borrador del asistente en memoria (por receta): conserva archivos ya cargados si el operador
// vuelve atrás o reintenta. No persiste en disco ni guarda contenido de archivos.
import type { Upload } from '../api/types';

export interface Draft {
  uploads: Record<string, Upload[]>;
  /** Una por intención de procesar (ADR-0010). Se reutiliza en reintentos y dobles clics. */
  idempotencyKey: string | null;
}

const drafts = new Map<string, Draft>();

export function getDraft(recipeId: string): Draft {
  let d = drafts.get(recipeId);
  if (!d) {
    d = { uploads: {}, idempotencyKey: null };
    drafts.set(recipeId, d);
  }
  return d;
}
export function clearDraft(recipeId: string): void {
  drafts.delete(recipeId);
}
export function resetIdempotencyKey(recipeId: string): void {
  getDraft(recipeId).idempotencyKey = null;
}
export function clearAllDrafts(): void {
  drafts.clear();
}

/** UUID v4 criptográfico. Sin API segura disponible, falla (no genera claves débiles). */
export function newKey(): string {
  const c = globalThis.crypto;
  if (c?.randomUUID) return c.randomUUID();
  if (c?.getRandomValues) {
    const b = c.getRandomValues(new Uint8Array(16));
    b[6] = ((b[6] as number) & 0x0f) | 0x40;
    b[8] = ((b[8] as number) & 0x3f) | 0x80;
    const h = Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');
    return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
  }
  throw new Error('Este navegador no ofrece generación segura de identificadores. Usá un navegador actualizado.');
}
