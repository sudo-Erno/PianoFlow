"""constant («Agregar columna fija»): misma columna y valor en todas las filas (ADR-0018).

Sirve para rotular filas (p. ej. «TOTAL») o para cruzar contra un resultado de una sola fila.
"""

from __future__ import annotations

from collections.abc import Mapping

import polars as pl

from ..dataset import ColumnType, Schema, polars_dtype
from ..recipes.schema import ConstantStep
from .base import OpContext, Operation, StepError, StepOutput, require_dataset
from .filter import literal


def _type(step: ConstantStep) -> ColumnType:
    if step.type == "decimal":
        if step.scale is None:
            raise StepError("missing_scale", "Una columna fija decimal requiere `scale`.", "scale")
        return ColumnType("decimal", step.scale)
    if step.scale is not None:
        raise StepError("type_mismatch", "`scale` solo aplica a decimales.", "scale")
    return ColumnType(step.type)


def infer(step: ConstantStep, schemas: Mapping[str, Schema]) -> Schema:
    sch = require_dataset(schemas, step.input, "input")
    if step.column in sch:
        raise StepError("column_collision", f"La columna «{step.column}» ya existe; elegí otro nombre.", "column")
    t = _type(step)
    literal(t, step.value, "value")
    return {**sch, step.column: t}


def run(step: ConstantStep, ctx: OpContext) -> StepOutput:
    ds = ctx.datasets[step.input]
    schema = infer(step, {step.input: ds.schema})
    t = schema[step.column]
    v = literal(t, step.value, "value")
    df = ds.df.with_columns(pl.lit(v, dtype=polars_dtype(t)).alias(step.column))
    return StepOutput(ds.with_df(df, schema))


OPERATION = Operation("constant", ConstantStep, infer, run)
