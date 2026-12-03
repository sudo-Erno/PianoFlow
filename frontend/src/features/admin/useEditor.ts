import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api, ApiError } from '../../api/client';
import type { AdminVersionView, RecipeError } from '../../api/adminTypes';
import type { RecipeDefinition } from '../../api/recipeDefinition';
import { errorMessage } from '../../messages/catalog';
import { clone, diffSummary, localIssues, mergeErrors, stepOfPath } from './model';

/** Configurable para pruebas. */
export const editorConfig = { validateDebounceMs: 500 };

export interface Conflict { author?: string; time?: string; remote?: AdminVersionView; diff?: string[]; loading?: boolean }
export type SaveState =
  | { status: 'idle' }
  | { status: 'saving' }
  | { status: 'saved'; at: string }
  | { status: 'error'; message: string };

const hhmm = (d = new Date()) =>
  new Intl.DateTimeFormat('es-AR', { timeZone: 'America/Argentina/Buenos_Aires', hour: '2-digit', minute: '2-digit', hour12: false }).format(d);

export function useEditor(initial: { view: AdminVersionView | null; def: RecipeDefinition }) {
  const [def, setDef] = useState<RecipeDefinition>(initial.def);
  const [view, setView] = useState<AdminVersionView | null>(initial.view);
  const [savedJson, setSavedJson] = useState(() => JSON.stringify(initial.def));
  const [serverErrors, setServerErrors] = useState<RecipeError[]>(initial.view?.validation.errors ?? []);
  const [checking, setChecking] = useState(false);
  const [saveState, setSaveState] = useState<SaveState>({ status: 'idle' });
  const [conflict, setConflict] = useState<Conflict | null>(null);
  const [idTaken, setIdTaken] = useState<string | null>(null);
  const defRef = useRef(def);
  const viewRef = useRef(view);
  const savingRef = useRef(false);
  defRef.current = def;
  viewRef.current = view;

  const defJson = useMemo(() => JSON.stringify(def), [def]);
  const dirty = defJson !== savedJson;

  const change = useCallback((fn: (d: RecipeDefinition) => void) => {
    setDef((prev) => { const d = clone(prev); fn(d); return d; });
    setIdTaken(null);
  }, []);

  // Validación en vivo (no guarda nada). Cancelable y con retardo.
  const first = useRef(true);
  useEffect(() => {
    if (first.current) { first.current = false; if (initial.view) return; }
    const ctrl = new AbortController();
    setChecking(true);
    const t = setTimeout(() => {
      api.admin.validate(JSON.parse(defJson) as RecipeDefinition, ctrl.signal)
        .then((r) => { if (!ctrl.signal.aborted) { setServerErrors(r.errors); setChecking(false); } })
        .catch((e: unknown) => {
          if (ctrl.signal.aborted || (e instanceof DOMException && e.name === 'AbortError')) return;
          setChecking(false); // no se pudo revisar ahora: se vuelve a intentar con el próximo cambio
        });
    }, editorConfig.validateDebounceMs);
    return () => { ctrl.abort(); clearTimeout(t); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [defJson]);

  const save = useCallback(async (): Promise<boolean> => {
    if (savingRef.current) return false;
    const snapshot = clone(defRef.current);
    const snapJson = JSON.stringify(snapshot);
    const v = viewRef.current;
    if (v && snapJson === savedJsonRef.current) return true;
    savingRef.current = true;
    setSaveState({ status: 'saving' });
    try {
      const res = v
        ? await api.admin.updateDraft(v.recipe_id, v.version, snapshot, v.definition_sha256)
        : await api.admin.createRecipe(snapshot);
      setView(res);
      viewRef.current = res;
      setSavedJson(snapJson);
      savedJsonRef.current = snapJson;
      if (JSON.stringify(defRef.current) === snapJson) setServerErrors(res.validation.errors);
      setSaveState({ status: 'saved', at: hhmm() });
      if (!v) window.history.replaceState(null, '', `/admin/recetas/${encodeURIComponent(res.recipe_id)}/versiones/${res.version}/editar`);
      return true;
    } catch (e) {
      if (e instanceof ApiError && e.code === 'EDIT_CONFLICT') {
        const d = e.details[0];
        setConflict({
          author: typeof d?.updated_by_display === 'string' ? d.updated_by_display : undefined,
          time: typeof d?.updated_at === 'string' ? hhmm(new Date(d.updated_at)) : undefined,
        });
        setSaveState({ status: 'idle' });
      } else if (e instanceof ApiError && e.code === 'RECIPE_ID_TAKEN') {
        setIdTaken(errorMessage(e, { recipe_id: snapshot.recipe_id }));
        setSaveState({ status: 'idle' });
      } else if (e instanceof ApiError && e.code === 'RECIPE_INVALID') {
        setServerErrors(e.details.filter((d) => d.path !== undefined).map((d) => ({ path: d.path ?? '', code: d.code ?? '', message_es: d.message_es ?? '' })));
        setSaveState({ status: 'error', message: 'No se pudo guardar: revisá los campos marcados.' });
      } else {
        setSaveState({ status: 'error', message: errorMessage(e) });
      }
      return false;
    } finally {
      savingRef.current = false;
    }
  }, []);
  const savedJsonRef = useRef(savedJson);
  savedJsonRef.current = savedJson;

  async function peekRemote() {
    const v = viewRef.current;
    if (!v) return;
    setConflict((c) => (c ? { ...c, loading: true } : c));
    try {
      const remote = await api.admin.getVersion(v.recipe_id, v.version);
      setConflict((c) => (c ? { ...c, loading: false, remote, diff: diffSummary(defRef.current, remote.definition) } : c));
    } catch (e) {
      setConflict((c) => (c ? { ...c, loading: false } : c));
      setSaveState({ status: 'error', message: errorMessage(e) });
    }
  }

  /** Reemplaza lo local por la última versión del servidor (acción explícita del admin). */
  function adoptRemote(remote: AdminVersionView) {
    setDef(clone(remote.definition));
    setView(remote);
    setSavedJson(JSON.stringify(remote.definition));
    setServerErrors(remote.validation.errors);
    setConflict(null);
    setSaveState({ status: 'idle' });
  }

  const local = useMemo(() => localIssues(def), [def]);
  const errors = useMemo(() => mergeErrors(local, serverErrors), [local, serverErrors]);
  const errorsByStep = useMemo(() => {
    const m: Record<number, RecipeError[]> = { 1: [], 2: [], 3: [], 4: [] };
    for (const e of errors) m[stepOfPath(e.path)]?.push(e);
    return m;
  }, [errors]);

  return {
    def, view, change, dirty, save, saveState, conflict, setConflict, peekRemote, adoptRemote,
    errors, errorsByStep, serverErrors, local, checking, idTaken, setDef,
  };
}
export type EditorApi = ReturnType<typeof useEditor>;
