import { describe, expect, it } from 'vitest';
import type { Normalizer } from '../src/api/recipeDefinition';
import { applyNormalizers, normalizerIssue } from '../src/lib/normalizers';

// Fixture compartida con el motor (Python). Se lee con glob para dar un mensaje claro si todavía no existe.
const files = import.meta.glob('../../fixtures/synthetic/normalizer_cases.json', { query: '?raw', import: 'default', eager: true }) as Record<string, string>;
interface Case { normalizers: Normalizer[]; input: string; expected: string | null }

describe('Paridad de limpiezas con el motor', () => {
  const raw = Object.values(files)[0];
  it('existe fixtures/synthetic/normalizer_cases.json', () => { expect(raw, 'falta fixtures/synthetic/normalizer_cases.json').toBeDefined(); });
  const cases: Case[] = raw ? (JSON.parse(raw) as Case[]) : [];
  it('tiene casos', () => { expect(cases.length).toBeGreaterThan(10); });
  it.each(cases.map((c, i) => [i, c] as const))('caso %i', (_i, c) => {
    expect(c.normalizers.map(normalizerIssue)).toEqual(c.normalizers.map(() => null));
    expect(applyNormalizers(c.input, c.normalizers), JSON.stringify(c)).toBe(c.expected);
  });
});

describe('Validación local de parámetros', () => {
  it('rechaza parámetros fuera de rango con mensajes en español', () => {
    expect(normalizerIssue({ fn: 'remove_chars', chars: '' })).toContain('escribí los caracteres a quitar, por ejemplo - . /');
    expect(normalizerIssue({ fn: 'remove_chars', chars: 'x'.repeat(21) })).toContain('20');
    expect(normalizerIssue({ fn: 'replace', find: '', with: 'a' })).toContain('texto a buscar');
    expect(normalizerIssue({ fn: 'pad_left', length: 0 })).toContain('largo');
    expect(normalizerIssue({ fn: 'pad_left', length: 5, char: '00' })).toContain('carácter de relleno');
    expect(normalizerIssue({ fn: 'keep_left', length: 201 })).toContain('1 y 200');
    expect(normalizerIssue({ fn: 'remove_chars', chars: '-./' })).toBeNull();
    expect(normalizerIssue('trim')).toBeNull();
  });
  it('ejemplos básicos', () => {
    expect(applyNormalizers('20-123.4', [{ fn: 'remove_chars', chars: '-.' }])).toBe('201234');
    expect(applyNormalizers('123', [{ fn: 'pad_left', length: 5 }])).toBe('00123');
    expect(applyNormalizers('Año Peña', ['strip_accents'])).toBe('Año Peña');
    expect(applyNormalizers('', ['empty_as_null', 'upper'])).toBeNull();
  });
});
