import { useEffect, useId, useState } from 'react';
import { api } from '../api/client';
import type { Artifact, ArtifactPreview } from '../api/types';
import { errorMessage } from '../messages/catalog';
import { Alert } from './Alert';

const PAGE_SIZE = 50;
const artifactLabel = (a: Artifact) => a.kind === 'issues' ? 'Inconsistencias' : 'Reporte final';

export function ResultPreview({ executionId, artifacts }: { executionId: string; artifacts: Artifact[] }) {
  const id = useId();
  const preferred = artifacts.find((a) => a.kind === 'report') ?? artifacts[0];
  const [selected, setSelected] = useState(preferred?.artifact_id);
  const artifact = artifacts.find((a) => a.artifact_id === selected) ?? preferred;
  const artifactId = artifact?.artifact_id;
  const [sheet, setSheet] = useState<string>();
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<ArtifactPreview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!artifactId) return;
    const ctrl = new AbortController();
    setLoading(true);
    setError(null);
    api.previewArtifact(executionId, artifactId, { sheet, offset, pageSize: PAGE_SIZE }, ctrl.signal)
      .then((result) => {
        if (ctrl.signal.aborted) return;
        setData(result);
        setLoading(false);
      })
      .catch((e: unknown) => {
        if (ctrl.signal.aborted) return;
        setError(errorMessage(e));
        setLoading(false);
      });
    return () => ctrl.abort();
  }, [executionId, artifactId, sheet, offset, attempt]);

  if (!artifact) return <p>No hay archivos disponibles para mostrar en esta prueba.</p>;
  const known = data?.artifact_id === artifactId ? data : null;
  const current = known && known.offset === offset && (sheet === undefined || known.sheet === sheet) ? known : null;
  const visible = !loading && !error ? current : null;

  return (
    <section className="result-preview card" aria-labelledby={`${id}-title`} data-testid="result-preview">
      <h4 id={`${id}-title`}>Vista previa del resultado</h4>
      <p>Revisá las columnas y los datos generados por la prueba. Podés cambiar de hoja y recorrer las filas.</p>
      <div className="toolbar">
        <div className="field">
          <label htmlFor={`${id}-file`}>Archivo de la vista previa</label>
          <select id={`${id}-file`} value={artifactId} disabled={loading}
            onChange={(e) => { setSelected(e.target.value); setSheet(undefined); setOffset(0); }}>
            {artifacts.map((a) => <option key={a.artifact_id} value={a.artifact_id}>{artifactLabel(a)}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor={`${id}-sheet`}>Hoja de la vista previa</label>
          <select id={`${id}-sheet`} value={sheet ?? known?.sheet ?? ''} disabled={loading || !known}
            onChange={(e) => { setSheet(e.target.value); setOffset(0); }}>
            {!known && <option value="">Leyendo hojas…</option>}
            {known?.sheets.map((name) => <option key={name} value={name}>{name}</option>)}
          </select>
        </div>
      </div>
      {(loading || (!error && !current)) && <p role="status">Cargando vista previa…</p>}
      {error && (
        <Alert tone="error" title="No pudimos mostrar la vista previa" assertive>
          <p>{error}</p>
          <button type="button" className="btn small" onClick={() => setAttempt((n) => n + 1)}>Reintentar vista previa</button>
        </Alert>
      )}
      {visible && (
        <>
          {visible.rows.length > 0 ? (
            <>
              <p role="status">Filas de Excel {visible.offset + 2} a {visible.offset + visible.rows.length + 1} · {visible.rows.length} {visible.rows.length === 1 ? 'fila en esta página' : 'filas en esta página'}</p>
              <div className="result-preview-scroll" role="region" aria-label={`Tabla de ${visible.sheet}`} tabIndex={0}>
                <table className="result-preview-table">
                  <caption className="visually-hidden">Vista previa de {artifactLabel(artifact)} — {visible.sheet}</caption>
                  <thead><tr><th scope="col">Fila Excel</th>{visible.columns.map((name, n) => <th key={n} scope="col">{name}</th>)}</tr></thead>
                  <tbody>{visible.rows.map((row, ix) => (
                    <tr key={visible.offset + ix}>
                      <th scope="row">{visible.offset + ix + 2}</th>
                      {visible.columns.map((_, cx) => <td key={cx}>{row[cx] ?? ''}</td>)}
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            </>
          ) : <p role="status">Esta hoja no tiene filas de datos para mostrar en esta página.</p>}
          <div className="actions">
            <button type="button" className="btn small" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>Filas anteriores</button>
            <button type="button" className="btn small" disabled={!visible.has_more} onClick={() => setOffset(offset + PAGE_SIZE)}>Filas siguientes</button>
          </div>
          {visible.truncated_columns && <p className="reason">La vista previa muestra las primeras 200 columnas de esta hoja.</p>}
          {visible.truncated_cells && <p className="reason">Los textos de más de 500 caracteres se muestran abreviados en la vista previa.</p>}
        </>
      )}
    </section>
  );
}
