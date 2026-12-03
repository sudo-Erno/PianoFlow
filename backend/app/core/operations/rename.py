"""rename: renombra columnas sin colisiones."""

from __future__ import annotations

from collections.abc import Mapping

from ..dataset import ROW_COL, Schema
from ..recipes.schema import RenameStep
from .base import OpContext, Operation, StepError, StepOutput, require_dataset


def infer(step: RenameStep, schemas: Mapping[str, Schema]) -> Schema:
    sch = require_dataset(schemas, step.input, "input")
    for old in step.mapping:
        if old not in sch:
            raise StepError("unknown_column", f"La columna «{old}» no existe.", f"mapping.{old}")
    out: Schema = {}
    for name, t in sch.items():
        new = step.mapping.get(name, name)
        if new == ROW_COL or new in out:
            raise StepError("column_collision", f"El nombre «{new}» colisiona con otra columna.", f"mapping.{name}")
        out[new] = t
    return out


def run(step: RenameStep, ctx: OpContext) -> StepOutput:
    ds = ctx.datasets[step.input]
    schema = infer(step, {step.input: ds.schema})
    return StepOutput(ds.with_df(ds.df.rename(dict(step.mapping)), schema))


OPERATION = Operation("rename", RenameStep, infer, run)
