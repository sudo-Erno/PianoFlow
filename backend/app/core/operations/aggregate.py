"""aggregate (group by): sum/count/min/max/mean con decimales exactos (enteros escalados)."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal, localcontext

import polars as pl

from ..dataset import ColumnType, Dataset, Schema, polars_dtype
from ..issues import Issue, IssueCode, Severity
from ..recipes.schema import AggregateStep, Measure
from .base import OpContext, Operation, StepError, StepOutput, require_dataset

_NUM = ("integer", "decimal")


def _out_type(m: Measure, sch: Schema, path: str) -> ColumnType:
    if m.fn == "count":
        if m.field is not None and m.field not in sch:
            raise StepError("unknown_column", f"La columna «{m.field}» no existe.", f"{path}.field")
        return ColumnType("integer")
    if m.field is None or m.field not in sch:
        raise StepError("unknown_column", f"{m.fn} requiere una columna existente.", f"{path}.field")
    t = sch[m.field]
    if m.fn in ("sum", "mean") and t.kind not in _NUM:
        raise StepError("type_mismatch", f"{m.fn} solo aplica a columnas numéricas («{m.field}»).", f"{path}.field")
    if m.fn in ("min", "max") and t.kind not in (*_NUM, "date"):
        raise StepError("type_mismatch", f"{m.fn} no aplica a texto («{m.field}»).", f"{path}.field")
    if m.fn == "mean":
        if m.scale is None:
            raise StepError("missing_scale", "mean requiere `scale`.", f"{path}.scale")
        return ColumnType("decimal", m.scale)
    return t


def infer(step: AggregateStep, schemas: Mapping[str, Schema]) -> Schema:
    sch = require_dataset(schemas, step.input, "input")
    out: Schema = {}
    for i, g in enumerate(step.group_by):
        if g not in sch:
            raise StepError("unknown_column", f"La columna «{g}» no existe.", f"group_by[{i}]")
        out[g] = sch[g]
    for i, m in enumerate(step.measures):
        if m.as_ in out:
            raise StepError("column_collision", f"El nombre «{m.as_}» está repetido.", f"measures[{i}].as")
        out[m.as_] = _out_type(m, sch, f"measures[{i}]")
    return out


def run(step: AggregateStep, ctx: OpContext) -> StepOutput:
    ds = ctx.datasets[step.input]
    out_schema = infer(step, {step.input: ds.schema})
    issues: list[Issue] = []
    exprs: list[pl.Expr] = []
    means: list[Measure] = []
    for m in step.measures:
        f = pl.col(m.field) if m.field else None
        if m.fn == "count":
            e = pl.len() if f is None else f.count()
            exprs.append(e.cast(pl.Int64).alias(m.as_))
        elif m.fn == "sum":
            exprs.append(f.sum().alias(m.as_))  # type: ignore[union-attr]
            nulls = ds.df[m.field].null_count()  # type: ignore[index]
            if nulls:
                issues.append(Issue(code=IssueCode.INVALID_VALUES, severity=Severity.INFO, step_id=step.id,
                                    column=m.field, count=nulls, params={"reason": "nulls_ignored_in_sum"}))
        elif m.fn == "min":
            exprs.append(f.min().alias(m.as_))  # type: ignore[union-attr]
        elif m.fn == "max":
            exprs.append(f.max().alias(m.as_))  # type: ignore[union-attr]
        else:
            means.append(m)
            exprs.append(f.sum().alias(f"__s_{m.as_}"))  # type: ignore[union-attr]
            exprs.append(f.count().cast(pl.Int64).alias(f"__c_{m.as_}"))  # type: ignore[union-attr]
    if step.group_by:
        res = ds.df.group_by(step.group_by, maintain_order=True).agg(exprs).sort(step.group_by, nulls_last=True)
    else:
        res = ds.df.select(exprs)
    mode = ROUND_HALF_UP if ctx.rounding == "half_up" else ROUND_HALF_EVEN
    for m in means:
        assert m.field is not None and m.scale is not None
        in_scale = ds.schema[m.field].scale
        vals: list[int | None] = []
        for s, c in zip(res[f"__s_{m.as_}"].to_list(), res[f"__c_{m.as_}"].to_list(), strict=True):
            if not c:
                vals.append(None)
                continue
            with localcontext() as lc:
                lc.prec = 60
                avg = (Decimal(s).scaleb(-in_scale) / Decimal(c)).quantize(Decimal(1).scaleb(-m.scale), rounding=mode)
                vals.append(int(avg.scaleb(m.scale)))
        res = res.drop([f"__s_{m.as_}", f"__c_{m.as_}"]).with_columns(pl.Series(m.as_, vals, dtype=pl.Int64()))
    res = res.select(list(out_schema))
    res = res.with_columns([pl.col(c).cast(polars_dtype(t)) for c, t in out_schema.items()])
    return StepOutput(Dataset(res, out_schema, None), issues)


OPERATION = Operation("aggregate", AggregateStep, infer, run)
