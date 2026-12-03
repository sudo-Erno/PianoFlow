"""calculate declarativo: árbol de operadores permitidos con aritmética Decimal exacta.

División: se calcula con 60 dígitos significativos y luego se cuantiza; es la única
operación no exacta en general. El redondeo ocurre solo en `round` y en la
cuantización final a `scale` (modo `numeric.rounding` salvo `round.mode`).
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal, InvalidOperation, localcontext

import polars as pl

from ..dataset import ROW_COL, ColumnType, Schema
from ..issues import Issue, IssueCode, IssueDetail, Severity
from ..recipes.schema import BinExpr, CalculateStep, ColumnRef, RoundExpr, ValueLit
from .base import OpContext, Operation, StepError, StepOutput, first_row, require_dataset, source_of

MAX_DEPTH = 5
INT64_MAX = 2**63 - 1


def _depth(node: object) -> int:
    if isinstance(node, (BinExpr, RoundExpr)):
        return 1 + max(_depth(a) for a in node.args)
    return 0


def _check(node: object, sch: Schema, path: str) -> None:
    if isinstance(node, ColumnRef):
        if node.column not in sch:
            raise StepError("unknown_column", f"La columna «{node.column}» no existe.", path)
        if sch[node.column].kind not in ("integer", "decimal"):
            raise StepError("type_mismatch", f"«{node.column}» no es numérica.", path)
    elif isinstance(node, (BinExpr, RoundExpr)):
        for i, a in enumerate(node.args):
            _check(a, sch, f"{path}.args[{i}]")


def infer(step: CalculateStep, schemas: Mapping[str, Schema]) -> Schema:
    sch = require_dataset(schemas, step.input, "input")
    if _depth(step.expr) > MAX_DEPTH:
        raise StepError("expr_too_deep", f"La expresión supera la profundidad máxima ({MAX_DEPTH}).", "expr")
    _check(step.expr, sch, "expr")
    if step.type == "decimal" and step.scale is None:
        raise StepError("missing_scale", "calculate de tipo decimal requiere `scale`.", "scale")
    if step.column in sch and not step.replace:
        raise StepError("column_collision", f"La columna «{step.column}» ya existe (usá replace: true).", "column")
    if step.column not in sch and step.replace:
        raise StepError("unknown_column", f"replace: true pero «{step.column}» no existe.", "column")
    out = dict(sch)
    out[step.column] = ColumnType("decimal", step.scale or 0) if step.type == "decimal" else ColumnType("integer")
    return out


def _mode(name: str) -> str:
    return ROUND_HALF_UP if name == "half_up" else ROUND_HALF_EVEN


class _Eval:
    def __init__(self, ds_df: pl.DataFrame, sch: Schema, rounding: str) -> None:
        self.df, self.sch, self.rounding = ds_df, sch, rounding
        self.n = ds_df.height
        self.div_zero: set[int] = set()  # posiciones (0-based)
        self.cache: dict[str, list[Decimal | None]] = {}

    def col(self, name: str) -> list[Decimal | None]:
        if name not in self.cache:
            t = self.sch[name]
            sc = t.scale if t.kind == "decimal" else 0
            self.cache[name] = [None if v is None else Decimal(v).scaleb(-sc) for v in self.df[name].to_list()]
        return self.cache[name]

    def ev(self, node: object) -> list[Decimal | None]:
        if isinstance(node, ColumnRef):
            return self.col(node.column)
        if isinstance(node, ValueLit):
            return [Decimal(node.value)] * self.n
        if isinstance(node, RoundExpr):
            (a,) = (self.ev(x) for x in node.args)
            q = Decimal(1).scaleb(-node.decimals)
            mode = _mode(node.mode or self.rounding)
            return [None if v is None else v.quantize(q, rounding=mode) for v in a]
        assert isinstance(node, BinExpr)
        a, b = (self.ev(x) for x in node.args)
        out: list[Decimal | None] = []
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            if x is None or y is None:
                out.append(None)
            elif node.op == "add":
                out.append(x + y)
            elif node.op == "sub":
                out.append(x - y)
            elif node.op == "mul":
                out.append(x * y)
            elif y == 0:
                self.div_zero.add(i)
                out.append(None)
            else:
                out.append(x / y)
        return out


def run(step: CalculateStep, ctx: OpContext) -> StepOutput:
    ds = ctx.datasets[step.input]
    out_schema = infer(step, {step.input: ds.schema})
    issues: list[Issue] = []
    details: list[IssueDetail] = []
    with localcontext() as lc:
        lc.prec = 60
        ev = _Eval(ds.df, ds.schema, ctx.rounding)
        raw = ev.ev(step.expr)
        scale = step.scale or 0 if step.type == "decimal" else 0
        q = Decimal(1).scaleb(-scale)
        mode = _mode(ctx.rounding)
        vals: list[int | None] = []
        bad: set[int] = set()
        for i, v in enumerate(raw):
            if v is None:
                vals.append(None)
                continue
            try:
                if step.type == "integer":
                    if v != v.to_integral_value():
                        raise InvalidOperation
                    n = int(v)
                else:
                    n = int(v.quantize(q, rounding=mode).scaleb(scale))
            except InvalidOperation:
                n = None  # type: ignore[assignment]
            if n is not None and abs(n) > INT64_MAX:
                n = None  # type: ignore[assignment]
            if n is None:
                bad.add(i)
            vals.append(n)
    rows = ds.df[ROW_COL].to_list() if ROW_COL in ds.df.columns else [None] * ds.df.height
    for reason, positions in (("division_by_zero", ev.div_zero), ("type", bad)):
        if not positions:
            continue
        pr = sorted(rows[i] for i in positions if rows[i] is not None)
        issues.append(Issue(code=IssueCode.INVALID_VALUES, severity=Severity.WARNING, step_id=step.id,
                            column=step.column, row_ref=pr[0] if pr else None, count=len(positions),
                            params={"reason": reason, "expected_type": step.type}))
        details += [IssueDetail(code=IssueCode.INVALID_VALUES, severity=Severity.WARNING, source=source_of(ds.origin, r),
                                step_id=step.id, row=r, column=step.column, reason=reason)
                    for r in pr[: ctx.detail_cap]]
    df = ds.df.with_columns(pl.Series(step.column, vals, dtype=pl.Int64()))
    # reordenar: si es nueva queda al final; si reemplaza conserva posición (with_columns lo hace)
    _ = first_row
    return StepOutput(ds.with_df(df, out_schema), issues, details)


OPERATION = Operation("calculate", CalculateStep, infer, run)
