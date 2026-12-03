import { useEffect, useRef, useState } from 'react';
import { api } from '../../api/client';
import type { RecipeInput, Upload } from '../../api/types';
import type { Draft } from '../../lib/drafts';
import { errorMessage, getMessage } from '../../messages/catalog';

export interface Item {
  key: string;
  name: string;
  state: 'uploading' | 'validating' | 'ready' | 'failed';
  upload?: Upload;
  error?: string;
}
type Items = Record<string, Item[]>;

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
let seq = 0;
const newItemKey = () => `f${(seq += 1)}`;

function fromDraft(draft: Draft): Items {
  const out: Items = {};
  for (const [id, ups] of Object.entries(draft.uploads)) {
    out[id] = ups.map((u) => ({ key: newItemKey(), name: u.original_filename, state: 'ready' as const, upload: u }));
  }
  return out;
}

export function readyUploads(items: Items): Record<string, Upload[]> {
  const out: Record<string, Upload[]> = {};
  for (const [id, list] of Object.entries(items)) {
    const ups = list.filter((i) => i.upload).map((i) => i.upload as Upload);
    if (ups.length) out[id] = ups;
  }
  return out;
}

/** Estado de carga de archivos por fuente (una o varias). Reutilizado por el operador y por la prueba del asistente. */
export function useUploads(opts: { recipeId: string; version: number; mode?: 'test'; draft: Draft; inputs: RecipeInput[] }) {
  const { recipeId, version, mode, draft, inputs } = opts;
  const [items, setItems] = useState<Items>(() => fromDraft(draft));
  const [errors, setErrors] = useState<Record<string, string | null>>({});
  const [announce, setAnnounce] = useState('');
  const [focusReq, setFocusReq] = useState<string | null>(null);
  const ref = useRef(items);
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);

  function apply(fn: (cur: Items) => Items) {
    const next = fn(ref.current);
    ref.current = next;
    draft.uploads = readyUploads(next);
    draft.idempotencyKey = null; // el payload cambió: nueva intención
    setItems(next);
  }
  const patch = (id: string, key: string, p: Partial<Item>) =>
    apply((c) => ({ ...c, [id]: (c[id] ?? []).map((i) => (i.key === key ? { ...i, ...p } : i)) }));
  const setErr = (id: string, msg: string | null) => setErrors((e) => ({ ...e, [id]: msg }));

  async function run(input: RecipeInput, key: string, file: File) {
    const id = input.input_id;
    try {
      let up = await api.uploadFile(recipeId, version, id, file, undefined, mode);
      let tries = 0;
      while (up.validation.status === 'validating' && tries < 40 && mounted.current) {
        patch(id, key, { state: 'validating' });
        await sleep(1500);
        up = await api.getUpload(up.upload_id);
        tries += 1;
      }
      if (!mounted.current) return;
      patch(id, key, { state: 'ready', upload: up, name: up.original_filename, error: undefined });
      const st = up.validation.status;
      setAnnounce(
        st === 'invalid' ? `${input.label}: el archivo tiene errores.`
          : st === 'valid_with_warnings' ? `${input.label}: archivo cargado con advertencias.`
          : `${input.label}: archivo cargado correctamente.`,
      );
    } catch (e) {
      if (!mounted.current) return;
      const msg = errorMessage(e, { file: file.name, source: input.label });
      const cur = ref.current[id]?.find((i) => i.key === key);
      if (cur?.upload) {
        patch(id, key, { state: 'ready', error: msg, name: cur.upload.original_filename });
        if (!input.multiple) setErr(id, msg);
      } else if (input.multiple) patch(id, key, { state: 'failed', error: msg });
      else {
        apply((c) => ({ ...c, [id]: (c[id] ?? []).filter((i) => i.key !== key) }));
        setErr(id, msg);
      }
    }
  }

  async function addFiles(input: RecipeInput, files: File[]) {
    const id = input.input_id;
    setErr(id, null);
    let accepted = files;
    if (input.multiple) {
      const cur = ref.current[id]?.length ?? 0;
      const max = input.multiple.max_files;
      accepted = files.slice(0, Math.max(0, max - cur));
      if (accepted.length < files.length) {
        const count = cur + files.length;
        setErr(id, `${getMessage('TOO_MANY_FILES', { source: input.label, count, max, excess: count - max })} Los archivos que sobraban no se subieron.`);
      }
    } else accepted = files.slice(0, 1);
    const created = accepted.map((f) => ({ key: newItemKey(), file: f }));
    if (!created.length) return;
    apply((c) => ({ ...c, [id]: [...(c[id] ?? []), ...created.map((x) => ({ key: x.key, name: x.file.name, state: 'uploading' as const }))] }));
    for (const x of created) {
      if (!mounted.current) return;
      await run(input, x.key, x.file);
    }
  }

  async function replaceFile(input: RecipeInput, key: string, file: File) {
    setErr(input.input_id, null);
    patch(input.input_id, key, { state: 'uploading', name: file.name, error: undefined });
    await run(input, key, file);
  }

  function remove(input: RecipeInput, key: string) {
    apply((c) => ({ ...c, [input.input_id]: (c[input.input_id] ?? []).filter((i) => i.key !== key) }));
    setErr(input.input_id, null);
    setAnnounce('Archivo quitado.');
  }

  function move(input: RecipeInput, key: string, dir: -1 | 1) {
    const list = [...(ref.current[input.input_id] ?? [])];
    const i = list.findIndex((x) => x.key === key);
    const j = i + dir;
    if (i < 0 || j < 0 || j >= list.length) return;
    [list[i], list[j]] = [list[j] as Item, list[i] as Item];
    apply((c) => ({ ...c, [input.input_id]: list }));
    setAnnounce(`“${(list[j] as Item).name}” ahora es el archivo ${j + 1} de ${list.length}.`);
    setFocusReq(`mv-${key}-${dir < 0 ? 'up' : 'down'}`);
  }

  /** Descarta archivos que el servidor rechazó (vencidos, inválidos); los demás se conservan. */
  function discard(inputId: string, index: number | null, message: string) {
    apply((c) => {
      const list = c[inputId] ?? [];
      return { ...c, [inputId]: index === null ? [] : list.filter((_, n) => n !== index) };
    });
    setErr(inputId, message);
  }

  useEffect(() => {
    if (!focusReq) return;
    document.getElementById(focusReq)?.focus();
    setFocusReq(null);
  }, [focusReq]);

  const all = Object.values(items).flat();
  const busy = all.some((i) => i.state === 'uploading' || i.state === 'validating');
  const failed = (id: string) => (items[id] ?? []).some((i) => i.state === 'failed');
  return {
    items, errors, announce, busy, failed, uploads: readyUploads(items),
    addFiles, replaceFile, remove, move, discard, setErr, inputs,
  };
}
export type UploadsApi = ReturnType<typeof useUploads>;
