"""Orquestación: validate_input(s) y run_recipe. Determinista; sin red ni DB."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections.abc import Mapping, Sequence
from pathlib import Path

from ..dataset import Dataset
from ..excel.checks import sha256_file
from ..excel.reader import ReadOutcome, missing_dataset, read_input, read_input_files
from ..excel.writer import write_issues, write_report
from ..issues import DetailCollector, Issue, IssueCode, IssueDetail, Severity
from ..operations.base import OpContext
from ..types import (
    ArtifactFile,
    ArtifactKind,
    FileValidationStatus,
    Headline,
    InputFileReport,
    InputValidationReport,
    JoinMetric,
    JoinStats,
    Limits,
    Metrics,
    RunContext,
    RunResult,
    RunStatus,
    status_from_issues,
)
from .registry import get_operation
from .schema import Recipe

log = logging.getLogger("pianoflow.core.executor")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def recipe_sha256(recipe: Recipe) -> str:
    canon = json.dumps(recipe.model_dump(mode="json", by_alias=True), sort_keys=True, separators=(",", ":"),
                       ensure_ascii=False)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def key_columns(recipe: Recipe) -> dict[str, frozenset[str]]:
    """Columnas de entrada usadas como clave en join/deduplicate (nulos -> EMPTY_KEY_VALUES)."""
    inputs = {i.id for i in recipe.inputs}
    out: dict[str, set[str]] = {i: set() for i in inputs}
    for s in recipe.steps:
        if s.op == "join":
            for side, cols in ((s.left, s.left_keys), (s.right, s.right_keys)):
                if side in inputs:
                    out[side].update(cols)
        elif s.op == "deduplicate" and s.input in inputs:
            out[s.input].update(s.keys)
    return {k: frozenset(v) for k, v in out.items()}


def _max_rows(recipe: Recipe) -> int | None:
    return recipe.limits.max_rows if recipe.limits else None


def validate_input(recipe: Recipe, input_id: str, path: Path, *, limits: Limits | None = None) -> InputFileReport:
    spec = recipe.input_spec(input_id)  # KeyError si no existe
    return read_input(spec, Path(path), limits or Limits(), _max_rows(recipe), key_columns(recipe)[input_id]).report


def _as_paths(inputs: Mapping[str, Path | Sequence[Path]]) -> dict[str, list[Path]]:
    out: dict[str, list[Path]] = {}
    for k, v in inputs.items():
        paths = [Path(v)] if isinstance(v, (str, Path)) else [Path(p) for p in v]
        if paths:  # lista vacía = no cargada
            out[k] = paths
    return out


def _hashes(recipe: Recipe, paths: Mapping[str, list[Path]]) -> dict[str, str]:
    """sha256 por entrada. Entradas múltiples: `id` = hash de los hashes en orden y `id#n` por archivo."""
    out: dict[str, str] = {}
    for spec in recipe.inputs:
        if spec.id not in paths:
            continue
        hs = [sha256_file(p) for p in paths[spec.id]]
        if spec.multiple is None and len(hs) == 1:
            out[spec.id] = hs[0]
            continue
        out[spec.id] = hashlib.sha256("\n".join(hs).encode("ascii")).hexdigest()
        for n, h in enumerate(hs, start=1):
            out[f"{spec.id}#{n}"] = h
    return out


def _read_all(
    recipe: Recipe, inputs: Mapping[str, list[Path]], limits: Limits
) -> tuple[dict[str, ReadOutcome], list[Issue]]:
    known = {i.id for i in recipe.inputs}
    unknown = set(inputs) - known
    if unknown:
        raise ValueError(f"Entradas desconocidas: {sorted(unknown)}")
    keys = key_columns(recipe)
    outcomes: dict[str, ReadOutcome] = {}
    extra: list[Issue] = []
    for spec in recipe.inputs:  # orden de la receta: determinista
        if spec.id in inputs:
            outcomes[spec.id] = read_input_files(spec, inputs[spec.id], limits, _max_rows(recipe), keys[spec.id])
        elif spec.required:
            extra.append(Issue(code=IssueCode.INPUT_MISSING, severity=Severity.BLOCKING, input_id=spec.id))
    return outcomes, extra


def validate_inputs(
    recipe: Recipe, inputs: Mapping[str, Path | Sequence[Path]], *, limits: Limits | None = None
) -> InputValidationReport:
    outcomes, extra = _read_all(recipe, _as_paths(inputs), limits or Limits())
    files = {k: o.report for k, o in outcomes.items()}
    all_issues = [*extra, *(i for f in files.values() for i in f.issues)]
    return InputValidationReport(recipe_id=recipe.recipe_id, recipe_version=recipe.version,
                                 status=status_from_issues(all_issues), files=files, issues=extra)


def _status(issues: list[Issue]) -> RunStatus:
    if any(i.severity == Severity.BLOCKING for i in issues):
        return RunStatus.FAILED
    if any(i.severity == Severity.WARNING for i in issues):
        return RunStatus.SUCCEEDED_WITH_WARNINGS
    return RunStatus.SUCCEEDED


def run_recipe(
    recipe: Recipe,
    inputs: Mapping[str, Path | Sequence[Path]],
    out_dir: Path,
    *,
    limits: Limits | None = None,
    context: RunContext | None = None,
) -> RunResult:
    t0 = time.monotonic()
    limits = limits or Limits()
    ctx = context or RunContext.now()
    out_dir = Path(out_dir)
    if not out_dir.is_dir() or any(out_dir.iterdir()):
        raise ValueError("out_dir debe existir y estar vacío")
    paths = _as_paths(inputs)
    hashes = _hashes(recipe, {k: v for k, v in paths.items() if k in {i.id for i in recipe.inputs}})

    outcomes, extra = _read_all(recipe, paths, limits)
    issues: list[Issue] = [*extra]
    collector = DetailCollector(limits.max_issue_detail_rows)
    for spec in recipe.inputs:
        if spec.id in outcomes:
            issues += outcomes[spec.id].report.issues
            collector.extend(outcomes[spec.id].details)

    metrics: Metrics | None = None
    datasets: dict[str, Dataset] = {}
    if not any(i.severity == Severity.BLOCKING for i in issues):
        for spec in recipe.inputs:
            o = outcomes.get(spec.id)
            datasets[spec.id] = o.dataset if o and o.dataset is not None else missing_dataset(spec)
        input_rows = {k: o.report.row_count or 0 for k, o in outcomes.items()}
        step_rows: dict[str, int] = {}
        joins: dict[str, JoinStats] = {}
        labels = {st.id: st.label or st.id for st in recipe.steps}
        excluded = duplicates = 0
        opctx_rounding = recipe.numeric.rounding
        for step in recipe.steps:
            res = get_operation(step.op).run(step, OpContext(datasets, opctx_rounding, limits.max_issue_detail_rows,
                                                                 limits.max_total_rows))
            datasets[step.id] = res.dataset
            step_rows[step.id] = res.dataset.height
            issues += res.issues
            collector.extend(res.details)
            excluded += res.excluded
            duplicates += res.duplicates
            if res.join_stats:
                joins[step.id] = res.join_stats
            if res.dataset.height > limits.max_total_rows:  # p. ej. expansión 1:N de un join
                res.issues.append(Issue(code=IssueCode.TOO_MANY_ROWS, severity=Severity.BLOCKING, step_id=step.id,
                                        params={"limit": limits.max_total_rows, "actual": res.dataset.height}))
                issues.append(res.issues[-1])
            if any(i.severity == Severity.BLOCKING for i in res.issues):
                break
        s = recipe.summary
        reported = s.joins_reported or [st.id for st in recipe.steps if st.op == "join"]
        join_metrics = [_join_metric(sid, labels[sid], joins[sid]) for sid in reported if sid in joins]
        first = joins.get(s.joins_reported[0]) if s.joins_reported else None
        ms = first
        headline = Headline(
            processed=input_rows.get(s.processed_input),
            matched=ms.matched_left_rows if ms else None,
            unmatched=ms.unmatched_left_rows if ms else None,
            duplicates=duplicates,
            excluded=excluded,
        )
        metrics = Metrics(input_rows=input_rows, step_rows=step_rows, joins=join_metrics, headline=headline)

    status = _status(issues)
    artifacts: list[ArtifactFile] = []
    if status != RunStatus.FAILED:
        assert metrics is not None
        counts = write_report(out_dir / "report.xlsx", recipe, datasets, ctx, issues=issues)
        status = _status(issues)
        metrics = metrics.model_copy(update={"headline": metrics.headline.model_copy(update={"output_rows": counts})})
        artifacts.append(_artifact(ArtifactKind.REPORT, out_dir / "report.xlsx", XLSX))
    write_issues(out_dir / "issues.xlsx", recipe, ctx, status, hashes, metrics, issues, collector.rows,
                 collector.truncated)
    artifacts.append(_artifact(ArtifactKind.ISSUES, out_dir / "issues.xlsx", XLSX))

    if _hashes(recipe, {k: v for k, v in paths.items() if k in {i.id for i in recipe.inputs}}) != hashes:
        raise RuntimeError("Un archivo de entrada cambió durante la ejecución")  # las entradas son inmutables

    if metrics is not None:
        metrics = metrics.model_copy(update={"duration_ms": int((time.monotonic() - t0) * 1000)})
    manifest = {
        "recipe_id": recipe.recipe_id,
        "recipe_version": recipe.version,
        "recipe_sha256": recipe_sha256(recipe),
        "executed_at": ctx.executed_at.isoformat(),
        "execution_id": ctx.execution_id,
        "status": status.value,
        "input_hashes": hashes,
        "metrics": metrics.model_dump(mode="json") if metrics else None,
        "issues": [i.model_dump(mode="json") for i in issues],
        "artifacts": [{"kind": a.kind.value, "filename": a.path.name, "sha256": a.sha256, "size_bytes": a.size_bytes}
                      for a in artifacts],
    }
    mpath = out_dir / "manifest.json"
    mpath.write_text(json.dumps(manifest, sort_keys=True, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    artifacts.append(_artifact(ArtifactKind.MANIFEST, mpath, "application/json"))
    log.info("run recipe=%s v=%s status=%s issues=%d", recipe.recipe_id, recipe.version, status.value, len(issues))
    return RunResult(status=status, recipe_id=recipe.recipe_id, recipe_version=recipe.version,
                     input_hashes=hashes, metrics=metrics, issues=issues, artifacts=artifacts)


def _join_metric(step_id: str, label: str, js: JoinStats) -> JoinMetric:
    return JoinMetric(step_id=step_id, label=label, left_rows=js.left_rows, right_rows=js.right_rows,
                      output_rows=js.output_rows, matched=js.matched_left_rows,
                      unmatched_left=js.unmatched_left_rows, unmatched_right=js.unmatched_right_rows,
                      null_key_rows=js.null_key_rows, duplicates_excluded=js.duplicate_key_rows)


def _artifact(kind: ArtifactKind, path: Path, media: str) -> ArtifactFile:
    return ArtifactFile(kind=kind, path=path, sha256=sha256_file(path), size_bytes=path.stat().st_size,
                        media_type=media)


_ = (FileValidationStatus, IssueDetail)
