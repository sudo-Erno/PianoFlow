import { describe, expect, it } from 'vitest';
import { API_CODES, CLIENT_CODES, ENGINE_CODES, KNOWN_CODES, getMessage, issueMessage } from '../src/messages/catalog';

describe('catálogo de mensajes (ADR-0013)', () => {
  const all = [...ENGINE_CODES, ...API_CODES, ...CLIENT_CODES];

  it('cubre todos los códigos de la tabla del ADR', () => {
    expect(all).toHaveLength(19 + 25 + 5);
    for (const c of all) expect(KNOWN_CODES, c).toContain(c);
  });

  it.each(all)('%s produce texto en español sin placeholders sin resolver', (code) => {
    const t = getMessage(code, { file: 'a.xlsx', source: 'Ventas', sheet: 'H', columns: ['x'] }, { supportRef: 'REF-1' });
    expect(t.length).toBeGreaterThan(10);
    expect(t).not.toMatch(/undefined|\{|\}|\[object/);
  });

  it('sin parámetros tampoco muestra undefined', () => {
    for (const c of all) expect(getMessage(c)).not.toMatch(/undefined|\{|\}|NaN/);
  });

  it('código desconocido cae en UNKNOWN_ERROR con código de soporte', () => {
    const t = getMessage('CODIGO_NUEVO_XYZ', {}, { supportRef: 'abc-123' });
    expect(t).toContain('Algo salió mal');
    expect(t).toContain('abc-123');
  });

  it('MISSING_COLUMNS indica archivo, hoja, columna y qué hacer', () => {
    const t = issueMessage(
      { code: 'MISSING_COLUMNS', severity: 'blocking', input_id: 'turnos', step_id: null, column: null, row_ref: null, count: 1, params: { columns: ['canal'] } },
      { file: 'turnos.xlsx', sheet: 'Turnos', source: 'Turnos' },
    );
    expect(t).toBe('Falta la columna “canal” de la hoja “Turnos” del archivo “turnos.xlsx”. Revisá que hayas elegido la exportación correcta.');
  });

  it('limita listas a 5 elementos con «y N más»', () => {
    const t = getMessage('MISSING_COLUMNS', { columns: ['a', 'b', 'c', 'd', 'e', 'f', 'g'] });
    expect(t).toContain('y 2 más');
  });

  it('ubica los vacíos causados por el posprocesamiento en las reglas de Salidas', () => {
    const text = getMessage('INVALID_VALUES', { phase: 'output', reason: 'emptied_by_normalize', count: 2, column: 'Código', sheet: 'Resultado' });
    expect(text).toContain('El posprocesamiento dejó 2 celdas vacías');
    expect(text).toContain('columna “Código” de la hoja “Resultado”');
    expect(text).toContain('Revisá las reglas de esa columna en Salidas');
    expect(text).not.toContain('archivo de origen');
  });
});
