import { useEffect, useRef } from 'react';

/** Lleva el foco al encabezado cuando cambia `key` (cambio de paso/pantalla). */
export function useFocusHeading<T extends HTMLElement>(key: unknown) {
  const ref = useRef<T>(null);
  useEffect(() => {
    ref.current?.focus();
  }, [key]);
  return ref;
}
