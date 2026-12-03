import { canAuthor } from '../../api/types';
import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api, ApiError } from '../../api/client';
import type { AdminRecipe, AdminVersionSummary, VersionStatus } from '../../api/adminTypes';
import { Alert } from '../../components/Alert';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { Dialog } from '../../components/Dialog';
import { useMe } from '../../components/MeContext';
import { formatDateTime } from '../../lib/format';
import { useLoad } from '../../lib/useLoad';
import { errorMessage } from '../../messages/catalog';

const STATUS: Record<VersionStatus, { label: string; icon: string; help: string }> = {
  draft: { label: 'Borrador', icon: '✎', help: 'Solo la ven los administradores del sector. Se puede editar.' },
  published: { label: 'Publicada', icon: '✔', help: 'La usan los operadores. No se puede editar.' },
  retired: { label: 'Retirada', icon: '⊘', help: 'Ya no se ofrece a operadores. Se conserva para auditoría.' },
  discarded: { label: 'Descartado', icon: '✖', help: 'Borrador descartado. Se conserva solo para auditoría.' },
};
type Action =
  | { kind: 'discard' | 'retire'; r: AdminRecipe; v: AdminVersionSummary }
  | { kind: 'draft-exists'; r: AdminRecipe; text: string; version?: number };

export function AdminRecipesPage() {
  const me = useMe();
  const navigate = useNavigate();
  const { data, error, loading, reload } = useLoad((s) => api.admin.listRecipes(s), []);
  const [q, setQ] = useState('');
  const [status, setStatus] = useState<'all' | VersionStatus>('all');
  const [act, setAct] = useState<Action | null>(null);
  const [msg, setMsg] = useState<{ tone: 'success' | 'error'; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  if (me && !canAuthor(me)) {
    return <Alert tone="error" title="No tenés permiso para esta sección" assertive><p>La administración de procesos es solo para usuarios con permiso para crear procesos.</p><Link className="btn" to="/">Ir a Procesos</Link></Alert>;
  }

  async function newVersion(r: AdminRecipe, v: AdminVersionSummary) {
    setBusy(true);
    try {
      const nv = await api.admin.newVersion(r.recipe_id, v.version);
      navigate(`/admin/recetas/${encodeURIComponent(r.recipe_id)}/versiones/${nv.version}/editar`, { state: { view: nv } });
    } catch (e) {
      if (e instanceof ApiError && e.code === 'DRAFT_EXISTS') {
        const d = r.versions.find((x) => x.status === 'draft');
        setAct({ kind: 'draft-exists', r, version: d?.version, text: errorMessage(e, { name: r.display_name, version: d?.version, author: d?.created_by?.display_name }) });
      } else setMsg({ tone: 'error', text: errorMessage(e) });
    } finally { setBusy(false); }
  }
  async function confirm() {
    if (!act || act.kind === 'draft-exists') return;
    const a = act; setAct(null); setBusy(true);
    try {
      if (a.kind === 'discard') await api.admin.discardDraft(a.r.recipe_id, a.v.version);
      else await api.admin.retire(a.r.recipe_id, a.v.version);
      setMsg({ tone: 'success', text: a.kind === 'discard' ? `Borrador v${a.v.version} descartado.` : `Versión v${a.v.version} retirada.` });
      reload();
    } catch (e) { setMsg({ tone: 'error', text: errorMessage(e) }); } finally { setBusy(false); }
  }

  const norm = (s: string) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
  const rows = (data ?? []).map((r) => ({
    r, versions: r.versions.filter((v) => (status === 'all' ? v.status !== 'discarded' : v.status === status)),
  })).filter((x) => x.versions.length > 0 && (!q || norm(x.r.display_name).includes(norm(q))));
  const editPath = (r: AdminRecipe, v: AdminVersionSummary) => `/admin/recetas/${encodeURIComponent(r.recipe_id)}/versiones/${v.version}/editar`;

  return (
    <>
      <h1>Recetas del sector{me ? ` ${me.sector.name}` : ''}</h1>
      <div className="actions"><Link className="btn primary" to="/admin/recetas/nueva" data-testid="new-recipe">Nueva receta</Link></div>
      <div className="toolbar">
        <div className="search"><label htmlFor="adm-q">Buscar</label><input id="adm-q" type="search" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <div className="field"><label htmlFor="adm-st">Estado</label>
          <select id="adm-st" value={status} onChange={(e) => setStatus(e.target.value as typeof status)}>
            <option value="all">Todos (sin descartados)</option>
            <option value="draft">Borrador</option><option value="published">Publicada</option>
            <option value="retired">Retirada</option><option value="discarded">Descartado</option>
          </select></div>
      </div>
      <div role="status" aria-live="polite">{msg && <Alert tone={msg.tone} title={msg.text} testId="admin-msg" />}</div>
      {loading && <p role="status">Cargando recetas…</p>}
      {error && <><Alert tone="error" title="No pudimos cargar las recetas" assertive><p>{error}</p></Alert><button type="button" className="btn" onClick={reload}>Reintentar</button></>}
      {!loading && !error && data && data.length === 0 && (
        <p data-testid="admin-empty">Todavía no hay recetas en tu sector. Creá la primera para que los operadores puedan usarla.</p>
      )}
      {!loading && !error && data && data.length > 0 && rows.length === 0 && <p>No hay recetas que coincidan con la búsqueda.</p>}
      <ul className="admin-list">
        {rows.map(({ r, versions }) => (
          <li key={r.recipe_id} className="card" data-testid={`admin-recipe-${r.recipe_id}`}>
            <h2>{r.display_name}{versions.some((v) => v.source === 'seed') && <span className="badge tone-neutral"> De ejemplo</span>}</h2>
            <ul className="versions">
              {versions.map((v) => {
                const st = STATUS[v.status];
                return (
                  <li key={v.version} data-testid={`ver-${r.recipe_id}-${v.version}`}>
                    <span className={`badge tone-${v.status === 'published' ? 'success' : v.status === 'draft' ? 'info' : 'neutral'}`} title={st.help}>
                      <span aria-hidden="true">{st.icon}</span> {st.label}
                    </span>{' '}
                    <strong>v{v.version}</strong> · {v.created_by?.display_name ?? 'Sistema'} · {formatDateTime(v.updated_at ?? v.created_at)}
                    <span className="visually-hidden"> — {st.help}</span>
                    <span className="row-actions">
                      {v.status === 'draft' && (
                        <>
                          <Link className="btn small" to={editPath(r, v)}>Editar borrador<span className="visually-hidden"> v{v.version} de {r.display_name}</span></Link>
                          <Link className="btn small" to={editPath(r, v)} state={{ step: 5 }}>Probar y publicar<span className="visually-hidden"> v{v.version}</span></Link>
                          <button type="button" className="btn small" aria-disabled={busy || undefined} onClick={() => !busy && setAct({ kind: 'discard', r, v })}>Descartar borrador<span className="visually-hidden"> v{v.version}</span></button>
                        </>
                      )}
                      {v.status === 'published' && (
                        <>
                          <button type="button" className="btn small" aria-disabled={busy || undefined} onClick={() => !busy && void newVersion(r, v)}>Crear nueva versión<span className="visually-hidden"> desde v{v.version}</span></button>
                          <button type="button" className="btn small" aria-disabled={busy || undefined} onClick={() => !busy && setAct({ kind: 'retire', r, v })}>Retirar<span className="visually-hidden"> v{v.version}</span></button>
                        </>
                      )}
                      {v.status === 'retired' && (
                        <>
                          <Link className="btn small" to={editPath(r, v)}>Ver<span className="visually-hidden"> v{v.version} de {r.display_name}</span></Link>
                          <button type="button" className="btn small" aria-disabled={busy || undefined} onClick={() => !busy && void newVersion(r, v)}>Crear nueva versión<span className="visually-hidden"> desde v{v.version}</span></button>
                        </>
                      )}
                    </span>
                  </li>
                );
              })}
            </ul>
          </li>
        ))}
      </ul>
      {act && act.kind !== 'draft-exists' && (
        <ConfirmDialog
          title={act.kind === 'discard' ? 'Descartar borrador' : 'Retirar versión'}
          message={act.kind === 'discard'
            ? `¿Descartar el borrador v${act.v.version} de “${act.r.display_name}”? Se pierden los cambios sin publicar. Esta acción no se puede deshacer. Los resultados de pruebas se conservan en el historial de pruebas hasta su vencimiento.`
            : `¿Retirar la versión v${act.v.version}? ${act.r.versions.some((x) => x.status === 'published' && x.version !== act.v.version) ? '' : `Los operadores dejarán de ver “${act.r.display_name}” hasta que publiques otra versión. `}Las ejecuciones anteriores no se modifican.`}
          confirmLabel={act.kind === 'discard' ? 'Descartar borrador' : 'Retirar versión'}
          onConfirm={() => void confirm()} onCancel={() => setAct(null)} />
      )}
      {act?.kind === 'draft-exists' && (
        <Dialog title="Ya hay un borrador" onClose={() => setAct(null)}>
          <p data-testid="draft-exists-text">{act.text}</p>
          <div className="actions">
            {act.version && <Link className="btn primary" to={`/admin/recetas/${encodeURIComponent(act.r.recipe_id)}/versiones/${act.version}/editar`} data-testid="go-draft">Ir al borrador</Link>}
            <button type="button" className="btn" onClick={() => setAct(null)}>Cancelar</button>
          </div>
        </Dialog>
      )}
    </>
  );
}
