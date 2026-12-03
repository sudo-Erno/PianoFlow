"""union: apila datasets declarados con el mismo conjunto de columnas, tipos y escala (ADR-0015 §1.2).

Nunca completa columnas con nulos ni deduplica. Orden: el de `inputs` y, dentro de cada dataset, el original.
`__row` se recodifica con un `slot` por entrada de origen para conservar la trazabilidad (ver dataset.py).
"""

from __future__ import annotations

from collections.abc import Mapping

import polars as pl

from ..dataset import ROW_COL, SLOT_SHIFT, ColumnType, Dataset, Schema, empty_dataset
from ..issues import Issue, IssueCode, Severity
from ..recipes.schema import UnionStep
from .base import OpContext, Operation, StepError, StepOutput, require_dataset


def _describe(t: ColumnType) -> str:
    return f"{t.kind} (escala {t.scale})" if t.kind == "decimal" else t.kind


def infer(step: UnionStep, schemas: Mapping[str, Schema]) -> Schema:
    if len(set(step.inputs)) != len(step.inputs):
        raise StepError("duplicate_id", "Un mismo dataset no puede apilarse dos veces.", "inputs")
    parts = [require_dataset(schemas, n, f"inputs[{i}]") for i, n in enumerate(step.inputs)]
    base = parts[0]
    for i, (name, sch) in enumerate(zip(step.inputs[1:], parts[1:], strict=True), start=1):
        missing = [c for c in base if c not in sch]
        extra = [c for c in sch if c not in base]
        if missing or extra:
            detail = []
            if missing:
                detail.append(f"le faltan las columnas {', '.join(f'«{c}»' for c in missing)}")
            if extra:
                detail.append(f"tiene columnas de más: {', '.join(f'«{c}»' for c in extra)}")
            raise StepError("union_schema_mismatch",
                            f"No se puede apilar «{name}» con «{step.inputs[0]}»: {' y '.join(detail)}.",
                            f"inputs[{i}]")
        for c, t in base.items():
            if sch[c] != t:
                raise StepError("union_schema_mismatch",
                                f"No se puede apilar «{name}» con «{step.inputs[0]}»: la columna «{c}» es "
                                f"{_describe(sch[c])} y en «{step.inputs[0]}» es {_describe(t)}.", f"inputs[{i}]")
    out: Schema = dict(base)
    if step.source_column is not None:
        if step.source_column in out:
            raise StepError("column_collision",
                            f"La columna «{step.source_column}» ya existe; elegí otro nombre para source_column.",
                            "source_column")
        out[step.source_column] = ColumnType("string")
    return out


def run(step: UnionStep, ctx: OpContext) -> StepOutput:
    sets = [ctx.datasets[n] for n in step.inputs]
    out_schema = infer(step, {n: d.schema for n, d in zip(step.inputs, sets, strict=True)})
    total = sum(d.height for d in sets)
    if total > ctx.max_total_rows:  # antes de materializar la unión
        issue = Issue(code=IssueCode.TOO_MANY_ROWS, severity=Severity.BLOCKING, step_id=step.id,
                      params={"limit": ctx.max_total_rows, "actual": total})
        return StepOutput(empty_dataset(out_schema, None), [issue])
    cols = list(sets[0].schema)
    track = all(ROW_COL in d.df.columns for d in sets)
    origins: list[str] = []

    def origin_name(d: Dataset, dataset_id: str, slot: int) -> str:
        if isinstance(d.origin, tuple):
            return d.origin[slot - 1]
        return d.origin or dataset_id

    frames: list[pl.DataFrame] = []
    for name, d in zip(step.inputs, sets, strict=True):
        df = d.df.select([ROW_COL, *cols] if track else cols)
        if track:
            if isinstance(d.origin, tuple):
                mapping: dict[int, int] = {}
                for slot, o in enumerate(d.origin, start=1):
                    if o not in origins:
                        origins.append(o)
                    mapping[slot] = origins.index(o) + 1
                slot_old = pl.col(ROW_COL) // (1 << SLOT_SHIFT)
                low = pl.col(ROW_COL) % (1 << SLOT_SHIFT)
                new_slot = slot_old.replace_strict(mapping, default=0, return_dtype=pl.Int64)
                df = df.with_columns((new_slot * (1 << SLOT_SHIFT) + low).alias(ROW_COL))
            else:
                o = origin_name(d, name, 0)
                if o not in origins:
                    origins.append(o)
                df = df.with_columns(
                    (pl.col(ROW_COL) % (1 << SLOT_SHIFT) + (origins.index(o) + 1) * (1 << SLOT_SHIFT)).alias(ROW_COL)
                )
        if step.source_column is not None:
            df = df.with_columns(pl.lit(name, dtype=pl.String()).alias(step.source_column))
        frames.append(df)
    out = pl.concat(frames, how="vertical")
    return StepOutput(Dataset(out, out_schema, tuple(origins) if track else None))


OPERATION = Operation("union", UnionStep, infer, run)
