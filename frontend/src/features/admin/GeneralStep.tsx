import { useState } from 'react';
import { useMe } from '../../components/MeContext';
import { RadioGroup, TextField, useEditorCtx, Shell } from './fields';
import { slugId } from './model';

export function GeneralStep({ created, idError }: { created: boolean; idError: string | null }) {
  const { def, change } = useEditorCtx();
  const me = useMe();
  const [idEdited, setIdEdited] = useState(false);
  const [changeId, setChangeId] = useState(false);
  const editableId = !created && (changeId || idEdited);
  return (
    <>
      <TextField path="display_name" label="Nombre del proceso" required maxLength={80} value={def.display_name}
        hint="Es lo que van a ver los operadores. Máximo 80 caracteres."
        onChange={(v) => change((d) => { d.display_name = v; if (!created && !idEdited) d.recipe_id = slugId(v, 64); })} />
      <TextField path="description" label="Descripción en una frase" required maxLength={200} value={def.description}
        hint="Aparece en la tarjeta del proceso." onChange={(v) => change((d) => { d.description = v; })} />
      {created ? (
        <p data-testid="recipe-id-fixed"><strong>Identificador:</strong> {def.recipe_id}. Se usa internamente y no se puede cambiar.</p>
      ) : (
        <>
          <TextField path="recipe_id" label="Identificador" value={def.recipe_id} disabled={!editableId}
            hint="Se usa internamente y no se puede cambiar después de guardar la primera versión. Se sugiere desde el nombre."
            onChange={(v) => { setIdEdited(true); change((d) => { d.recipe_id = v; }); }} />
          {!editableId && <button type="button" className="btn small" onClick={() => setChangeId(true)}>Cambiar identificador</button>}
        </>
      )}
      {idError && <p role="alert" className="field-error" data-testid="id-taken"><span aria-hidden="true">✖ </span>{idError}</p>}
      <p><strong>Sector:</strong> {me?.sector.name ?? '…'} (lo define tu usuario; no se elige)</p>
      <RadioGroup
        path="numeric.rounding" required legend="¿Cómo se redondean los importes calculados?" value={def.numeric?.rounding}
        hint="Aplica a promedios y cuentas. PENDIENTE_VALIDACIÓN_FUNCIONAL: confirmá la política con el sector."
        options={[
          { value: 'half_up', label: 'La mitad hacia arriba (como REDONDEAR de Excel)', help: '2,345 pasa a 2,35' },
          { value: 'half_even', label: 'Redondeo bancario (la mitad al par)', help: '2,345 pasa a 2,34' },
        ]}
        onChange={(v) => change((d) => { d.numeric = { rounding: v as 'half_up' | 'half_even' }; })}
      />
      <Shell path="functional_validation" label="Validación funcional" group>
        {() => <p>⏳ Pendiente: la prueba técnica no la reemplaza. La aprueba el sector.</p>}
      </Shell>
    </>
  );
}
