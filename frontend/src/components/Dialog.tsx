import { useEffect, useRef, type ReactNode } from 'react';

/** Diálogo de alerta genérico: foco al título, Escape cierra, Tab queda dentro, devuelve el foco al abrir. */
export function Dialog({ title, children, onClose, wide }: { title: string; children: ReactNode; onClose: () => void; wide?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  const titleRef = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    titleRef.current?.focus();
    return () => opener?.focus?.();
  }, []);
  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === 'Escape') { e.stopPropagation(); onClose(); return; }
    if (e.key !== 'Tab' || !ref.current) return;
    const f = Array.from(ref.current.querySelectorAll<HTMLElement>('button, [href], input, select, textarea')).filter((x) => !x.hasAttribute('disabled'));
    const first = f[0]; const last = f[f.length - 1];
    if (e.shiftKey && (document.activeElement === first || document.activeElement === titleRef.current)) { e.preventDefault(); last?.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first?.focus(); }
  }
  return (
    <div className="modal-backdrop">
      <div ref={ref} className={`modal${wide ? ' wide' : ''}`} role="alertdialog" aria-modal="true" aria-labelledby="dlg2-title" onKeyDown={onKeyDown}>
        <h2 id="dlg2-title" ref={titleRef} tabIndex={-1}>{title}</h2>
        {children}
      </div>
    </div>
  );
}
