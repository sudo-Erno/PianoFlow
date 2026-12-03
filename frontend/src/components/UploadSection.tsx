import { useRef, useState } from 'react';
import type { RecipeInput } from '../api/types';
import type { UploadsApi } from '../features/executions/useUploads';
import { ConfirmDialog } from './ConfirmDialog';
import { MultiUploadZone } from './MultiUploadZone';
import { UploadZone } from './UploadZone';

type Pending =
  | { kind: 'replace'; input: RecipeInput; key: string; file?: File }
  | { kind: 'remove'; input: RecipeInput; key: string };

/** Una zona de carga por fuente (un archivo o varios). Compartida entre el flujo del operador y la prueba del asistente. */
export function UploadSection({ inputs, up }: { inputs: RecipeInput[]; up: UploadsApi }) {
  const [pending, setPending] = useState<Pending | null>(null);
  const openers = useRef<Record<string, () => void>>({});

  function confirm() {
    const p = pending;
    setPending(null);
    if (!p) return;
    if (p.kind === 'remove') up.remove(p.input, p.key);
    else if (p.file) void up.replaceFile(p.input, p.key, p.file);
    else setTimeout(() => openers.current[p.input.input_id]?.(), 0);
  }
  const nameOf = (p: Pending) => up.items[p.input.input_id]?.find((i) => i.key === p.key)?.name ?? '';

  return (
    <>
      {inputs.map((inp) => {
        const id = inp.input_id;
        const list = up.items[id] ?? [];
        if (inp.multiple) {
          return (
            <MultiUploadZone
              key={id}
              input={inp}
              items={list}
              error={up.errors[id] ?? null}
              onAdd={(fs) => void up.addFiles(inp, fs)}
              onReplace={(key, f) => void up.replaceFile(inp, key, f)}
              onRequestRemove={(key) => setPending({ kind: 'remove', input: inp, key })}
              onMove={(key, d) => up.move(inp, key, d)}
            />
          );
        }
        const item = list[0];
        const busyState = item?.state === 'uploading' || item?.state === 'validating' ? item.state : null;
        return (
          <UploadZone
            key={id}
            input={inp}
            upload={item?.upload}
            busy={busyState}
            fileName={item?.name}
            error={up.errors[id] ?? null}
            onFile={(f) => (item ? void up.replaceFile(inp, item.key, f) : void up.addFiles(inp, [f]))}
            onRemove={() => item && setPending({ kind: 'remove', input: inp, key: item.key })}
            onRequestReplace={(f) => {
              if (!item) return;
              if (item.upload?.validation.status === 'invalid') {
                if (f) void up.replaceFile(inp, item.key, f);
                else openers.current[id]?.();
              } else setPending({ kind: 'replace', input: inp, key: item.key, file: f });
            }}
            registerOpen={(fn) => { openers.current[id] = fn; }}
          />
        );
      })}
      {pending && (
        <ConfirmDialog
          title={pending.kind === 'remove' ? 'Quitar archivo' : 'Reemplazar archivo'}
          message={
            pending.kind === 'remove'
              ? `¿Quitar “${nameOf(pending)}”? Vas a tener que volver a cargarlo.`
              : `¿Reemplazar “${nameOf(pending)}” por otro archivo? El actual se descarta; los demás archivos no cambian.`
          }
          confirmLabel={pending.kind === 'remove' ? 'Quitar' : 'Reemplazar'}
          onConfirm={confirm}
          onCancel={() => setPending(null)}
        />
      )}
    </>
  );
}
