import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../../api/client';
import type { RecipeListItem } from '../../api/types';
import { Alert } from '../../components/Alert';
import { useFocusHeading } from '../../components/hooks';
import { formatDateTime } from '../../lib/format';
import { statusInfo } from '../../lib/status';
import { useLoad } from '../../lib/useLoad';

const norm = (s: string) => s.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase();

function lastRun(r: RecipeListItem): string {
  if (!r.last_execution) return 'Todavía no ejecutaste este proceso';
  const s = statusInfo(r.last_execution.status);
  const when = r.last_execution.finished_at ? `${formatDateTime(r.last_execution.finished_at)} · ` : '';
  return `Última ejecución: ${when}${s.label}`;
}

export function RecipesPage() {
  const { data, error, loading, reload } = useLoad((s) => api.listRecipes(s), []);
  const [query, setQuery] = useState('');
  const h1 = useFocusHeading<HTMLHeadingElement>('recipes');

  const filtered = useMemo(() => {
    const q = norm(query.trim());
    if (!data) return [];
    if (!q) return data;
    return data.filter((r) => norm(`${r.display_name} ${r.description}`).includes(q));
  }, [data, query]);

  return (
    <>
      <h1 ref={h1} tabIndex={-1}>¿Qué proceso necesitás realizar?</h1>

      {loading && <p role="status" data-testid="recipes-loading">Cargando procesos…</p>}
      {error && (
        <Alert tone="error" title="No pudimos cargar los procesos" assertive>
          <p>{error}</p>
          <button type="button" className="btn small" onClick={reload}>Reintentar</button>
        </Alert>
      )}

      {data && data.length === 0 && (
        <Alert tone="info" title="No tenés procesos habilitados" testId="recipes-empty">
          <p>Pedí acceso a tu responsable de sector.</p>
        </Alert>
      )}

      {data && data.length > 1 && (
        <div className="search">
          <label htmlFor="buscar-proceso">Buscar proceso</label>
          <input id="buscar-proceso" type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Escribí una palabra…" />
        </div>
      )}

      {data && data.length > 0 && filtered.length === 0 && (
        <div role="status" data-testid="recipes-no-results">
          <p>No encontramos procesos con “{query}”. Probá con otra palabra o borrá la búsqueda.</p>
          <button type="button" className="btn" onClick={() => setQuery('')}>Borrar búsqueda</button>
        </div>
      )}

      {filtered.length > 0 && (
        <ul className="grid" data-testid="recipe-list">
          {filtered.map((r) => (
            <li key={r.recipe_id} className="card recipe-card" data-testid={`recipe-card-${r.recipe_id}`}>
              <h2>{r.display_name}</h2>
              <p>{r.description}</p>
              <p className="meta">Sector: {r.sector.name}</p>
              <p className="meta">{lastRun(r)}</p>
              <Link className="btn primary" to={`/procesos/${encodeURIComponent(r.recipe_id)}`} aria-label={`Iniciar: ${r.display_name}`} data-testid={`start-${r.recipe_id}`}>
                Iniciar
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
