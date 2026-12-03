const TZ = 'America/Argentina/Buenos_Aires';

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return 'No disponible';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return 'No disponible';
  const parts = new Intl.DateTimeFormat('es-AR', {
    timeZone: TZ, day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false,
  }).formatToParts(d);
  const g = (t: string) => parts.find((p) => p.type === t)?.value ?? '';
  return `${g('day')}/${g('month')}/${g('year')} ${g('hour')}:${g('minute')}`;
}

function formatDay(day: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day);
  return m ? `${m[3]}/${m[2]}/${m[1]}` : day;
}

export function formatPeriod(p: { date_from: string; date_to: string } | null | undefined): string {
  if (!p) return 'No se pudo determinar';
  return p.date_from === p.date_to ? formatDay(p.date_from) : `${formatDay(p.date_from)} al ${formatDay(p.date_to)}`;
}

const nf = new Intl.NumberFormat('es-AR');
export function formatCount(n: number | null | undefined, unit = 'filas'): string {
  if (n === null || n === undefined) return 'No disponible';
  return `${nf.format(n)} ${n === 1 && unit === 'filas' ? 'fila' : unit}`;
}
