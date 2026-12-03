import type { JoinMetric } from '../api/types';
import { formatNumber } from '../messages/catalog';

const n = (v: number | null | undefined, unit: string) => (v === null || v === undefined ? 'No disponible' : `${formatNumber(v)} ${unit}`);

/** «Detalle por cruce»: una tarjeta por cruce informado. Sin coincidencia ≠ sin problema. */
export function JoinMetrics({ joins, testId = 'join-metrics' }: { joins: JoinMetric[]; testId?: string }) {
  if (!joins.length) return null;
  return (
    <>
      <h2>Detalle por cruce</h2>
      <ul className="join-list" data-testid={testId}>
        {joins.map((j, idx) => {
          const label = j.label?.trim() || `Cruce ${idx + 1}`;
          const review = (j.unmatched_left ?? 0) > 0 || (j.duplicates_excluded ?? 0) > 0;
          const unknown = j.unmatched_left == null || j.matched == null;
          const dup = j.duplicates_excluded;
          return (
            <li key={`${j.step_id}-${idx}`} className="card" data-testid={`join-${j.step_id}`} data-review={review ? 'true' : 'false'}>
              <h3>{label}</h3>
              <p data-testid={`join-line-${j.step_id}`}>
                {label}: {n(j.matched, 'emparejadas').replace(/^No disponible$/, 'emparejadas: No disponible')}, {n(j.unmatched_left, 'sin coincidencia').replace(/^No disponible$/, 'sin coincidencia: No disponible')}
                {dup ? `, ${formatNumber(dup)} ${dup === 1 ? 'duplicada excluida' : 'duplicadas excluidas'}` : ''}
              </p>
              <p className="reason">Filas revisadas: {n(j.left_rows, 'filas')}</p>
              <p data-testid={`join-flag-${j.step_id}`}>
                {review ? <><span aria-hidden="true">⚠</span> Requiere revisión: descargá «Inconsistencias». Sin coincidencia no significa que esté bien.</>
                  : unknown ? <><span aria-hidden="true">ℹ</span> Algunas cifras no están disponibles.</>
                  : <><span aria-hidden="true">✔</span> Sin registros para revisar en este cruce.</>}
              </p>
            </li>
          );
        })}
      </ul>
    </>
  );
}
