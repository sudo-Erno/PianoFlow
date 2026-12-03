import { useState } from 'react';
import type { RecipeDefinition } from '../../api/recipeDefinition';
import { Alert } from '../../components/Alert';
import { clone } from './model';

/** Vista avanzada: JSON editable solo para administradores con conocimientos técnicos. Se valida igual. */
export function AdvancedJson({ def, readOnly, onApply, onClose }: { def: RecipeDefinition; readOnly: boolean; onApply: (d: RecipeDefinition) => void; onClose: () => void }) {
  const [text, setText] = useState(() => JSON.stringify(def, null, 2));
  const [error, setError] = useState<string | null>(null);
  function apply() {
    try {
      const v = JSON.parse(text) as unknown;
      if (typeof v !== 'object' || v === null || Array.isArray(v)) throw new Error('x');
      const d = clone(v) as RecipeDefinition;
      d.inputs ??= []; d.steps ??= [];
      d.outputs ??= { sheets: [] }; d.outputs.sheets ??= [];
      d.summary ??= {};
      setError(null);
      onApply(d);
    } catch {
      setError('No se puede mostrar en los pasos hasta corregir: el texto no es un JSON válido (revisá comas, llaves y comillas).');
    }
  }
  return (
    <section aria-labelledby="adv-title" data-testid="advanced">
      <h2 id="adv-title" tabIndex={-1}>Vista avanzada (JSON)</h2>
      <Alert tone="warning" title="Es para personas con conocimientos técnicos.">
        <p>Los cambios se validan igual y pueden modificar lo que ves en los pasos.</p>
      </Alert>
      <label htmlFor="adv-text">Definición de la receta</label>
      <textarea id="adv-text" className="json" rows={22} spellCheck={false} value={text} readOnly={readOnly}
        onChange={(e) => setText(e.target.value)} aria-describedby={error ? 'adv-err' : undefined} data-testid="advanced-text" />
      {error && <p role="alert" id="adv-err" className="field-error" data-testid="advanced-error"><span aria-hidden="true">✖ </span>{error}</p>}
      <div className="actions">
        {!readOnly && <button type="button" className="btn primary" onClick={apply} data-testid="advanced-apply">Aplicar cambios</button>}
        <button type="button" className="btn" onClick={onClose}>Volver a los pasos</button>
      </div>
    </section>
  );
}
