import { canAuthor } from './api/types';
import type { ReactNode } from 'react';
import { Link, Route, Routes } from 'react-router-dom';
import { useMe } from './components/MeContext';
import { Layout } from './components/Layout';
import { HistoryPage } from './features/executions/HistoryPage';
import { ExecutionPage } from './features/executions/ExecutionPage';
import { WizardPage } from './features/executions/WizardPage';
import { AdminRecipesPage } from './features/admin/AdminRecipesPage';
import { EditorPage } from './features/admin/EditorPage';
import { RecipesPage } from './features/recipes/RecipesPage';

/** Protección de cliente solo de cortesía: el backend autoriza cada llamada. */
function AdminGuard({ children }: { children: ReactNode }) {
  const me = useMe();
  if (!me) return <p role="status">Cargando…</p>;
  if (!canAuthor(me)) {
    return (
      <>
        <h1>No tenés permiso para esta sección</h1>
        <p>La administración de procesos es solo para usuarios con permiso para crear procesos.</p>
        <Link className="btn primary" to="/">Ir a Procesos</Link>
      </>
    );
  }
  return <>{children}</>;
}

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<RecipesPage />} />
        <Route path="procesos/:recipeId" element={<WizardPage />} />
        <Route path="ejecuciones/:executionId" element={<ExecutionPage />} />
        <Route path="historial" element={<HistoryPage />} />
        <Route path="admin/recetas" element={<AdminGuard><AdminRecipesPage /></AdminGuard>} />
        <Route path="admin/recetas/nueva" element={<AdminGuard><EditorPage /></AdminGuard>} />
        <Route path="admin/recetas/:recipeId/versiones/:version/editar" element={<AdminGuard><EditorPage /></AdminGuard>} />
        <Route
          path="*"
          element={
            <>
              <h1>No encontramos esa página</h1>
              <Link className="btn primary" to="/">Ir a Procesos</Link>
            </>
          }
        />
      </Route>
    </Routes>
  );
}
