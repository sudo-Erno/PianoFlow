import { useEffect, useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import { api, ApiError } from '../api/client';
import { canAuthor, type Me } from '../api/types';
import { clearAllDrafts } from '../lib/drafts';
import { errorMessage } from '../messages/catalog';
import { Alert } from './Alert';
import { MeContext } from './MeContext';

export function Layout() {
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [helpOpen, setHelpOpen] = useState(false);

  useEffect(() => {
    const ctrl = new AbortController();
    api.getMe(ctrl.signal).then((m) => {
      const prev = sessionStorage.getItem('pf_uid');
      if (prev && prev !== m.user_id) clearAllDrafts();
      sessionStorage.setItem('pf_uid', m.user_id);
      setMe(m);
    }).catch((e: unknown) => {
      if (e instanceof DOMException && e.name === 'AbortError') return;
      setError(errorMessage(e instanceof ApiError ? e : new ApiError('UNKNOWN_ERROR')));
    });
    return () => ctrl.abort();
  }, []);

  return (
    <MeContext.Provider value={me}>
      <a className="skip-link" href="#contenido">Saltar al contenido</a>
      {me?.dev_auth && <div className="dev-banner" data-testid="dev-banner">Entorno de desarrollo — usuarios ficticios</div>}
      <header className="topbar">
        <NavLink to="/" className="brand">PianoFlow</NavLink>
        <nav aria-label="Navegación principal" className="topnav">
          <NavLink to="/" end>Procesos</NavLink>
          <NavLink to="/historial">Historial</NavLink>
          {me && canAuthor(me) && <NavLink to="/admin/recetas">Recetas</NavLink>}
        </nav>
        <div className="topinfo" data-testid="user-info">
          {me && (
            <span>
              Sector: {me.sector.name} · <span>{me.display_name}</span>
            </span>
          )}
          <button
            type="button"
            className="link-button"
            aria-expanded={helpOpen}
            aria-controls="panel-ayuda"
            onClick={() => setHelpOpen((v) => !v)}
          >
            Ayuda
          </button>
        </div>
      </header>
      {helpOpen && (
        <section id="panel-ayuda" className="help-panel" aria-label="Ayuda">
          <h2>¿Qué archivo tengo que subir?</h2>
          <p>En cada proceso vas a ver una zona por archivo, con su nombre, un ejemplo y los formatos admitidos. Cargá la exportación que corresponde a cada zona; la revisamos al instante y te avisamos qué corregir.</p>
          <p>Si algo no se resuelve, avisá a soporte e indicá el código que aparece en el mensaje.</p>
        </section>
      )}
      <main id="contenido" className="content">
        {error ? <Alert tone="error" title="No pudimos identificarte" assertive>{error}</Alert> : <Outlet />}
      </main>
    </MeContext.Provider>
  );
}
