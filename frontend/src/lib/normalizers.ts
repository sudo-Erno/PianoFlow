// Réplica en TypeScript de las limpiezas del motor (ADR-0016 §2). SOLO para la vista previa del asistente,
// calculada sobre un texto de ejemplo que escribe el administrador. El motor (Python) es la fuente de verdad;
// tests/normalizers.parity.test.ts compara ambos con fixtures/synthetic/normalizer_cases.json.
import type { Normalizer } from '../api/recipeDefinition';

export type ParamKind = 'chars' | 'find' | 'with' | 'length' | 'char';
export interface NormalizerInfo {
  fn: string;
  /** Nombre en la interfaz. */
  label: string;
  example: string;
  params: ParamKind[];
}

// Los nombres de las 8 limpiezas que ya existían se conservan tal cual (los usan los recorridos E2E).
export const NORMALIZER_CATALOG: NormalizerInfo[] = [
  { fn: 'trim', label: 'Quitar espacios al principio y al final', example: '“ A1 ” → “A1”', params: [] },
  { fn: 'collapse_whitespace', label: 'Juntar espacios repetidos', example: '“A  B” → “A B”', params: [] },
  { fn: 'remove_spaces', label: 'Quitar todos los espacios', example: '“A 1 B” → “A1B”', params: [] },
  { fn: 'upper', label: 'Pasar a mayúsculas', example: '“ab” → “AB”', params: [] },
  { fn: 'lower', label: 'Pasar a minúsculas', example: '“AB” → “ab”', params: [] },
  { fn: 'capitalize', label: 'Primera Letra En Mayúscula', example: '“juan PEREZ” → “Juan Perez”', params: [] },
  { fn: 'strip_accents', label: 'Quitar acentos', example: '“Sucursal Córdoba” → “Sucursal Cordoba”', params: [] },
  { fn: 'strip_leading_zeros', label: 'Quitar ceros a la izquierda', example: '“00123” → “123”', params: [] },
  { fn: 'digits_only', label: 'Dejar solo los números', example: '“20-123” → “20123”', params: [] },
  { fn: 'alnum_only', label: 'Dejar solo letras y números', example: '“A-1/b” → “A1b”', params: [] },
  { fn: 'remove_chars', label: 'Quitar caracteres', example: 'quitando - . / : “20-123.4” → “201234”', params: ['chars'] },
  { fn: 'replace', label: 'Reemplazar texto', example: 'cambiando “S/N” por “SN”', params: ['find', 'with'] },
  { fn: 'pad_left', label: 'Completar a la izquierda', example: 'a 5 con 0: “123” → “00123”', params: ['length', 'char'] },
  { fn: 'keep_left', label: 'Quedarse con los primeros N caracteres', example: 'primeros 3: “ABCDE” → “ABC”', params: ['length'] },
  { fn: 'keep_right', label: 'Quedarse con los últimos N caracteres', example: 'últimos 3: “ABCDE” → “CDE”', params: ['length'] },
  { fn: 'empty_as_null', label: 'Tratar el texto vacío como sin dato', example: '“” → vacío', params: [] },
];
export const catalogInfo = (fn: string): NormalizerInfo | undefined => NORMALIZER_CATALOG.find((n) => n.fn === fn);

export const normalizerFn = (n: Normalizer): string => (typeof n === 'string' ? n : n.fn);
export const normalizerObj = (n: Normalizer): Record<string, unknown> => (typeof n === 'string' ? { fn: n } : { ...n });

/** Contrato de ADR-0016 §2 (sin caracteres de control; imprimibles). */
// eslint-disable-next-line no-control-regex
const CONTROL = /[\u0000-\u001f\u007f-\u009f]/;
const cp = (s: string) => Array.from(s);

/** Mensaje en español si los parámetros no cumplen el contrato; null si está bien. */
export function normalizerIssue(n: Normalizer): string | null {
  const o = normalizerObj(n);
  const info = catalogInfo(String(o.fn));
  if (!info) return `La limpieza “${String(o.fn)}” no existe.`;
  const str = (k: string) => (typeof o[k] === 'string' ? (o[k] as string) : '');
  switch (info.fn) {
    case 'remove_chars': {
      const c = cp(str('chars'));
      if (c.length < 1) return 'Quitar caracteres: escribí los caracteres a quitar, por ejemplo - . /';
      if (c.length > 20) return 'Quitar caracteres: pueden ser hasta 20 caracteres.';
      if (CONTROL.test(str('chars'))) return 'Quitar caracteres: solo caracteres que se vean (sin saltos de línea ni tabulaciones).';
      return null;
    }
    case 'replace': {
      const f = cp(str('find')); const w = cp(str('with'));
      if (f.length < 1) return 'Reemplazar texto: escribí el texto a buscar.';
      if (f.length > 50 || w.length > 50) return 'Reemplazar texto: hasta 50 caracteres en cada campo.';
      if (CONTROL.test(str('find')) || CONTROL.test(str('with'))) return 'Reemplazar texto: sin saltos de línea ni tabulaciones.';
      return null;
    }
    case 'pad_left': {
      const l = o.length;
      if (typeof l !== 'number' || !Number.isInteger(l) || l < 1 || l > 50) return 'Completar a la izquierda: indicá el largo final, entre 1 y 50.';
      const ch = o.char === undefined ? '0' : str('char');
      if (cp(ch).length !== 1 || CONTROL.test(ch)) return 'Completar a la izquierda: el carácter de relleno tiene que ser uno solo, por ejemplo 0.';
      return null;
    }
    case 'keep_left':
    case 'keep_right': {
      const l = o.length;
      if (typeof l !== 'number' || !Number.isInteger(l) || l < 1 || l > 200) return `${info.label}: indicá una cantidad entre 1 y 200.`;
      return null;
    }
    default:
      return null;
  }
}

function stripAccents(v: string): string {
  // NFD y se descartan las marcas combinantes, salvo la tilde (U+0303) sobre n/N: «ñ» se conserva (ADR-0016 §2).
  let out = '';
  let prev = '';
  for (const c of v.normalize('NFD')) {
    if (/\p{Mn}/u.test(c) && !(c === '\u0303' && (prev === 'n' || prev === 'N'))) continue;
    out += c;
    prev = c;
  }
  return out.normalize('NFC');
}

/** Aplica una limpieza. `null` = dato faltante. */
function applyOne(v: string, n: Normalizer): string | null {
  const o = normalizerObj(n);
  switch (o.fn) {
    case 'trim': return v.replace(/^[\s\u001c-\u001f]+|[\s\u001c-\u001f]+$/gu, '');
    case 'collapse_whitespace': return v.replace(/\s+/gu, ' ');
    case 'remove_spaces': return v.replace(/\s+/gu, '');
    case 'upper': return v.toUpperCase();
    case 'lower': return v.toLowerCase();
    // Como str.capitalize() por cada palabra separada por espacios: «pérez-gOMEZ» → «Pérez-gomez».
    case 'capitalize': return v.replace(/\S+/gu, (w) => { const c = cp(w); return c[0]!.toUpperCase() + c.slice(1).join('').toLowerCase(); });
    case 'strip_accents': return stripAccents(v);
    case 'strip_leading_zeros': return v === '' ? v : (v.replace(/^0+/, '') || '0');
    case 'digits_only': return v.replace(/[^0-9]/g, '');
    case 'alnum_only': return v.replace(/[^\p{L}\p{N}]/gu, '');
    case 'remove_chars': { const set = new Set(cp(String(o.chars ?? ''))); return cp(v).filter((c) => !set.has(c)).join(''); }
    case 'replace': { const f = String(o.find ?? ''); return f ? v.split(f).join(String(o.with ?? '')) : v; }
    case 'pad_left': {
      const len = Number(o.length); const ch = o.char === undefined ? '0' : String(o.char); const c = cp(v);
      return c.length >= len ? v : ch.repeat(len - c.length) + v;
    }
    case 'keep_left': return cp(v).slice(0, Number(o.length)).join('');
    case 'keep_right': { const c = cp(v); const k = Number(o.length); return k >= c.length ? v : c.slice(c.length - k).join(''); }
    case 'empty_as_null': return v === '' ? null : v;
    default: return v;
  }
}

/** Aplica las limpiezas en el orden de la lista; si el valor pasa a vacío (null) se detiene. */
export function applyNormalizers(value: string | null, list: Normalizer[]): string | null {
  let v = value;
  for (const n of list) {
    if (v === null) return null;
    v = applyOne(v, n);
  }
  return v;
}
