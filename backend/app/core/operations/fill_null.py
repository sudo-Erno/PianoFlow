"""fill_null («Completar vacíos»): reemplaza nulos de columnas elegidas por un valor fijo (ADR-0018).

Es una política explícita de la receta (p. ej. «sin ventas en el día = 0»), por eso no emite observaciones.
"""

from __future__ import annotations

from collections.abc import Mapping

import polars as pl

from ..dataset import Schema, polars_dtype
from ..recipes.schema import FillNullStep
from .base import OpContext, Operation, StepError, StepOutput, require_dataset
from .filter import literal


def infer(step: FillNullStep, schemas: Mapping[str, Schema]) -> Schema:
    sch = require_dataset(schemas, step.input, "input")
    for c, v in step.values.items():
        if c not in sch:
            raise StepError("unknown_column", f"La columna «{c}» no existe.", f"values.{c}")
        literal(sch[c], v, f"values.{c}")
    return dict(sch)


def run(step: FillNullStep, ctx: OpContext) -> StepOutput:
    ds = ctx.datasets[step.input]
    schema = infer(step, {step.input: ds.schema})
    df = ds.df
    for c, v in step.values.items():
        if df[c].null_count():
            df = df.with_columns(pl.col(c).fill_null(pl.lit(literal(schema[c], v, ""), dtype=polars_dtype(schema[c]))))
    return StepOutput(ds.with_df(df, schema))


OPERATION = Operation("fill_null", FillNullStep, infer, run)
