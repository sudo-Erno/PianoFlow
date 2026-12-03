"""filter seguro: condiciones declarativas; las filas excluidas siempre se reportan."""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import date
from decimal import Decimal, localcontext

import polars as pl

from ..dataset import ColumnType, Schema
from ..issues import Issue, IssueCode, Severity
from ..recipes.schema import Condition, FilterStep
from .base import OpContext, Operation, StepError, StepOutput, first_row, require_dataset, row_details

_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ORDERED = {"gt", "gte", "lt", "lte"}


def literal(t: ColumnType, v: str | int, path: str) -> object:
    if t.kind == "string":
        if not isinstance(v, str):
            raise StepError("type_mismatch", "El valor debe ser texto.", path)
        return v
    if t.kind == "integer":
        if isinstance(v, str):
            raise StepError("type_mismatch", "El valor debe ser un número entero.", path)
        return v
    if t.kind == "decimal":
        if not isinstance(v, str):
            raise StepError("type_mismatch", "Los decimales se escriben como texto (\"100.00\").", path)
        try:
            with localcontext() as ctx:
                ctx.prec = 60
                scaled = Decimal(v).scaleb(t.scale)
                if scaled != scaled.to_integral_value():
                    raise StepError("type_mismatch", "El valor tiene más decimales que la columna.", path)
                return int(scaled)
        except ArithmeticError as e:
            raise StepError("type_mismatch", "Valor decimal inválido.", path) from e
    if not isinstance(v, str) or not _ISO.match(v):
        raise StepError("type_mismatch", "Las fechas se escriben AAAA-MM-DD.", path)
    try:
        return date.fromisoformat(v)
    except ValueError as e:
        raise StepError("type_mismatch", "Fecha inválida.", path) from e


def _check(cond: Condition, sch: Schema, i: int) -> None:
    p = f"conditions[{i}]"
    if cond.column not in sch:
        raise StepError("unknown_column", f"La columna «{cond.column}» no existe.", f"{p}.column")
    t = sch[cond.column]
    if cond.op in _ORDERED and t.kind == "string":
        raise StepError("type_mismatch", "Comparaciones de orden no aplican a texto.", f"{p}.op")
    if cond.value_column is not None:  # ADR-0018
        if cond.value_column not in sch:
            raise StepError("unknown_column", f"La columna «{cond.value_column}» no existe.", f"{p}.value_column")
        if sch[cond.value_column] != t:
            raise StepError("type_mismatch", "Las dos columnas a comparar deben ser del mismo tipo.", f"{p}.value_column")
        return
    if cond.op == "in":
        for v in cond.values or []:
            literal(t, v, f"{p}.values")
    elif cond.op not in ("not_null", "is_null"):
        assert cond.value is not None
        literal(t, cond.value, f"{p}.value")


def infer(step: FilterStep, schemas: Mapping[str, Schema]) -> Schema:
    sch = require_dataset(schemas, step.input, "input")
    for i, c in enumerate(step.conditions):
        _check(c, sch, i)
    return dict(sch)


def _expr(cond: Condition, t: ColumnType) -> pl.Expr:
    col = pl.col(cond.column)
    if cond.op == "not_null":
        return col.is_not_null()
    if cond.op == "is_null":
        return col.is_null()
    if cond.op == "in":
        vals = [literal(t, v, "") for v in cond.values or []]
        return col.is_in(vals).fill_null(False)
    lit = pl.col(cond.value_column) if cond.value_column else pl.lit(literal(t, cond.value, ""))  # type: ignore[arg-type]
    e = {"eq": col == lit, "ne": col != lit, "gt": col > lit, "gte": col >= lit, "lt": col < lit, "lte": col <= lit}[
        cond.op
    ]
    return e.fill_null(False)


def run(step: FilterStep, ctx: OpContext) -> StepOutput:
    ds = ctx.datasets[step.input]
    exprs = [_expr(c, ds.schema[c.column]) for c in step.conditions]
    keep = pl.all_horizontal(exprs) if step.match == "all" else pl.any_horizontal(exprs)
    keep = keep.fill_null(False)
    kept = ds.df.filter(keep)
    dropped = ds.df.filter(~keep)
    issues: list[Issue] = []
    if kept.height + dropped.height != ds.df.height:
        issues.append(Issue(code=IssueCode.CONTROL_MISMATCH, severity=Severity.BLOCKING, step_id=step.id,
                            params={"rule": "filter_partition", "expected": ds.df.height,
                                    "actual": kept.height + dropped.height}))
    details = []
    if dropped.height:
        issues.append(Issue(code=IssueCode.ROWS_EXCLUDED, severity=Severity.INFO, step_id=step.id,
                            row_ref=first_row(dropped), count=dropped.height, params={"reason": step.reason}))
        details = row_details(IssueCode.ROWS_EXCLUDED, Severity.INFO, dropped, ds.origin, step.id,
                              ctx.detail_cap, reason=step.reason)
    return StepOutput(ds.with_df(kept), issues, details, excluded=dropped.height)


OPERATION = Operation("filter", FilterStep, infer, run)
