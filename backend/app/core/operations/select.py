"""select: conserva columnas en el orden indicado."""

from __future__ import annotations

from collections.abc import Mapping

from ..dataset import ROW_COL, Schema
from ..recipes.schema import SelectStep
from .base import OpContext, Operation, StepError, StepOutput, require_columns, require_dataset


def infer(step: SelectStep, schemas: Mapping[str, Schema]) -> Schema:
    sch = require_dataset(schemas, step.input, "input")
    require_columns(sch, step.columns, "columns")
    if len(set(step.columns)) != len(step.columns):
        raise StepError("duplicate_column", "Hay columnas repetidas en select.", "columns")
    return {c: sch[c] for c in step.columns}


def run(step: SelectStep, ctx: OpContext) -> StepOutput:
    ds = ctx.datasets[step.input]
    cols = [ROW_COL, *step.columns] if ROW_COL in ds.df.columns else list(step.columns)
    return StepOutput(ds.with_df(ds.df.select(cols), {c: ds.schema[c] for c in step.columns}))


OPERATION = Operation("select", SelectStep, infer, run)
