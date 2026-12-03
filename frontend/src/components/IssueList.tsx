import type { Issue } from '../api/types';
import { issueMessage, type IssueContext } from '../messages/catalog';

const ICON = { blocking: '✖', warning: '⚠', info: 'ℹ' } as const;
const LABEL = { blocking: 'Bloqueo', warning: 'Advertencia', info: 'Aviso' } as const;

type CtxArg = IssueContext | ((i: Issue) => IssueContext);

export function IssueList({ issues, ctx, testId }: { issues: Issue[]; ctx?: CtxArg; testId?: string }) {
  if (issues.length === 0) return null;
  return (
    <ul className="issue-list" data-testid={testId ?? 'issue-list'}>
      {issues.map((i, idx) => (
        <li key={`${i.code}-${idx}`} data-severity={i.severity} data-code={i.code}>
          <strong><span aria-hidden="true">{ICON[i.severity] ?? 'ℹ'}</span> {LABEL[i.severity] ?? 'Aviso'}:</strong>{' '}
          {issueMessage(i, typeof ctx === 'function' ? ctx(i) : ctx)}
        </li>
      ))}
    </ul>
  );
}
