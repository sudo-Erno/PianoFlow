import { statusInfo } from '../lib/status';

export function StatusBadge({ status }: { status: string }) {
  const s = statusInfo(status);
  return (
    <span className={`badge tone-${s.tone}`} data-testid="status-badge" data-status={status}>
      <span aria-hidden="true">{s.icon}</span> {s.label}
    </span>
  );
}
