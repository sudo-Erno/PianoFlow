"""normalize («Limpiar valores»): limpiezas de texto sobre columnas string de cualquier dataset anterior.

`into` escribe el resultado en una columna nueva y conserva la original (ADR-0016 §3). No elimina filas.
"""

from __future__ import annotations

from collections.abc import Mapping

import polars as pl

from ..dataset import ColumnType, Schema
from ..issues import Issue, IssueCode, Severity
from ..normalizers import normalize_value
from ..recipes.schema import NormalizeStep
from .base import OpContext, Operation, StepError, StepOutput, require_dataset


def infer(step: NormalizeStep, schemas: Mapping[str, Schema]) -> Schema:
    sch = require_dataset(schemas, step.input, "input")
    for c in step.columns:
        if c not in sch:
            raise StepError("unknown_column", f"La columna «{c}» no existe.", f"columns.{c}")
        if sch[c].kind != "string":
            raise StepError("type_mismatch", f"normalize solo aplica a columnas de texto («{c}»).", f"columns.{c}")
    out: Schema = dict(sch)
    if step.into:
        seen: set[str] = set()
        for c, new in step.into.items():
            if c not in step.columns:
                raise StepError("unknown_column", f"La columna «{c}» no está entre las columnas a limpiar.",
                                f"into.{c}")
            if new in sch or new in seen:
                raise StepError("column_collision", f"La columna nueva «{new}» ya existe; elegí otro nombre.",
                                f"into.{c}")
            seen.add(new)
            out[new] = ColumnType("string")
    return out


def run(step: NormalizeStep, ctx: OpContext) -> StepOutput:
    ds = ctx.datasets[step.input]
    df = ds.df
    issues: list[Issue] = []
    into = step.into or {}
    for col, specs in step.columns.items():
        before = df[col].to_list()
        # Regla fija: tras limpiar, un texto vacío es siempre nulo (ADR-0016 §3; se ve como null_label).
        vals = [None if (r := normalize_value(v, specs)) == "" else r for v in before]
        dest = into.get(col, col)
        emptied = sum(1 for b, a in zip(before, vals, strict=True) if b not in (None, "") and a in (None, ""))
        if emptied:
            issues.append(Issue(code=IssueCode.INVALID_VALUES, severity=Severity.INFO, step_id=step.id, column=dest,
                                count=emptied, params={"reason": "emptied_by_normalize"}))
        df = df.with_columns(pl.Series(dest, vals, dtype=pl.String()))
    schema = infer(step, {step.input: ds.schema})
    return StepOutput(ds.with_df(df, schema), issues)


OPERATION = Operation("normalize", NormalizeStep, infer, run)
