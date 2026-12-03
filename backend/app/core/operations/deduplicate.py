"""deduplicate con política explícita; nunca silenciosa."""

from __future__ import annotations

from collections.abc import Mapping

import polars as pl

from ..dataset import Schema
from ..issues import Issue, IssueCode, Severity
from ..recipes.schema import DeduplicateStep
from .base import OpContext, Operation, StepError, StepOutput, first_row, require_dataset, row_details


def infer(step: DeduplicateStep, schemas: Mapping[str, Schema]) -> Schema:
    sch = require_dataset(schemas, step.input, "input")
    for i, k in enumerate(step.keys):
        if k not in sch:
            raise StepError("unknown_column", f"La columna «{k}» no existe.", f"keys[{i}]")
    return dict(sch)


def run(step: DeduplicateStep, ctx: OpContext) -> StepOutput:
    ds = ctx.datasets[step.input]
    keys = list(step.keys)
    sev = Severity(step.report)
    parts = []
    for k in keys:
        e = pl.col(k).is_null()
        if ds.schema[k].kind == "string":
            e = e | (pl.col(k) == "")
        parts.append(e)
    empty = pl.any_horizontal(parts)
    df = ds.df.with_row_index("__i")
    issues: list[Issue] = []
    details = []
    keyed = df.filter(~empty)
    nk = df.filter(empty)
    if nk.height:
        issues.append(Issue(code=IssueCode.EMPTY_KEY_VALUES, severity=sev, step_id=step.id, column=", ".join(keys),
                            row_ref=first_row(nk), count=nk.height, params={"keys": keys, "side": "left"}))
        details += row_details(IssueCode.EMPTY_KEY_VALUES, sev, nk, ds.origin, step.id, ctx.detail_cap,
                               ", ".join(keys), "null_key")
    marked = keyed.with_columns(
        pl.len().over(keys).alias("__n"), pl.int_range(pl.len()).over(keys).alias("__rank")
    )
    affected = marked.filter(pl.col("__n") > 1)
    removed_mask = (pl.col("__rank") > 0) if step.keep == "first" else (pl.col("__n") > 1)
    removed = marked.filter(removed_mask)
    remove_idx = removed["__i"].to_list()
    kept = df.filter(~pl.col("__i").is_in(remove_idx)) if remove_idx else df
    kept = kept.drop("__i")
    if affected.height:
        distinct = affected.select(keys).unique().height
        issues.append(Issue(code=IssueCode.DUPLICATE_KEYS, severity=sev, step_id=step.id, column=", ".join(keys),
                            row_ref=first_row(affected), count=affected.height,
                            params={"keys": keys, "distinct_keys": distinct, "keep": step.keep}))
        details += row_details(IssueCode.DUPLICATE_KEYS, sev, removed, ds.origin, step.id, ctx.detail_cap,
                               ", ".join(keys), "duplicate_key")
    if removed.height:
        issues.append(Issue(code=IssueCode.ROWS_EXCLUDED, severity=Severity.INFO, step_id=step.id,
                            row_ref=first_row(removed), count=removed.height, params={"reason": "duplicate_key"}))
    return StepOutput(ds.with_df(kept), issues, details, excluded=removed.height, duplicates=affected.height)


OPERATION = Operation("deduplicate", DeduplicateStep, infer, run)
