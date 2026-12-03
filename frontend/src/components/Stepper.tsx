export const STEPS = ['Proceso', 'Cargar archivos', 'Revisar y procesar', 'Resultados'] as const;

export function Stepper({ current }: { current: 1 | 2 | 3 | 4 }) {
  return (
    <nav aria-label="Pasos del proceso">
      <p className="step-label" data-testid="step-label">Paso {current} de 4</p>
      <ol className="stepper" data-testid="stepper">
        {STEPS.map((label, i) => {
          const n = i + 1;
          const done = n < current;
          return (
            <li key={label} aria-current={n === current ? 'step' : undefined} className={done ? 'done' : undefined}>
              <span aria-hidden="true">{done ? '✔ ' : `${n}. `}</span>
              {label}
              {done && <span className="visually-hidden"> (completado)</span>}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
