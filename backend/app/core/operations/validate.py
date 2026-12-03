"""validate: controles que no transforman (su salida es igual a la entrada)."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, localcontext

import polars as pl

from ..dataset import Dataset, Schema, to_decimal
from ..issues import Issue, IssueCode, IssueDetail, Severity
from ..recipes.schema import (
    RuleNotNull,
    RuleRowCountEquals,
    RuleSumEquals,
    RuleUnique,
    ValidateStep,
)
from .base import OpContext, Operation, StepError, StepOutput, first_row, require_dataset, row_details


def infer(step: ValidateStep, schemas: Mapping[str, Schema]) -> Schema:
    sch = require_dataset(schemas, step.input, "input")
    for i, r in enumerate(step.rules):
        p = f"rules[{i}]"
        if isinstance(r, (RuleNotNull, RuleUnique)):
            for c in r.columns:
                if c not in sch:
                    raise StepError("unknown_column", f"La columna «{c}» no existe.", f"{p}.columns")
        else:
            other = require_dataset(schemas, r.other_dataset, f"{p}.other_dataset")
            if isinstance(r, RuleSumEquals):
                if r.column not in sch or sch[r.column].kind not in ("integer", "decimal"):
                    raise StepError("type_mismatch", f"«{r.column}» debe existir y ser numérica.", f"{p}.column")
                if r.other_column not in other or other[r.other_column].kind not in ("integer", "decimal"):
                    raise StepError("type_mismatch", f"«{r.other_column}» debe existir y ser numérica.",
                                    f"{p}.other_column")
    return dict(sch)


def _total(ds: Dataset, col: str) -> Decimal:
    t = ds.schema[col]
    s = ds.df[col].sum() or 0
    return to_decimal(int(s), t.scale if t.kind == "decimal" else 0)


def run(step: ValidateStep, ctx: OpContext) -> StepOutput:
    ds = ctx.datasets[step.input]
    sev = Severity(step.severity)
    issues: list[Issue] = []
    details: list[IssueDetail] = []
    for r in step.rules:
        if isinstance(r, RuleNotNull):
            for c in r.columns:
                bad = ds.df.filter(pl.col(c).is_null())
                if bad.height:
                    issues.append(Issue(code=IssueCode.INVALID_VALUES, severity=sev, step_id=step.id, column=c,
                                        row_ref=first_row(bad), count=bad.height,
                                        params={"reason": "null_not_allowed"}))
                    details += row_details(IssueCode.INVALID_VALUES, sev, bad, ds.origin, step.id,
                                           ctx.detail_cap, c, "null_not_allowed")
        elif isinstance(r, RuleUnique):
            cols = list(r.columns)
            nn = ds.df.filter(~pl.any_horizontal([pl.col(c).is_null() for c in cols]))
            dups = nn.filter(pl.len().over(cols) > 1) if nn.height else nn
            if dups.height:
                issues.append(Issue(code=IssueCode.DUPLICATE_KEYS, severity=sev, step_id=step.id,
                                    column=", ".join(cols), row_ref=first_row(dups), count=dups.height,
                                    params={"keys": cols, "distinct_keys": dups.select(cols).unique().height}))
                details += row_details(IssueCode.DUPLICATE_KEYS, sev, dups, ds.origin, step.id, ctx.detail_cap,
                                       ", ".join(cols), "duplicate_key")
        elif isinstance(r, RuleRowCountEquals):
            other = ctx.datasets[r.other_dataset]
            if other.height != ds.height:
                issues.append(Issue(code=IssueCode.CONTROL_MISMATCH, severity=sev, step_id=step.id,
                                    params={"rule": "row_count_equals", "expected": other.height,
                                            "actual": ds.height}))
        elif isinstance(r, RuleSumEquals):
            other = ctx.datasets[r.other_dataset]
            with localcontext() as lc:
                lc.prec = 60
                a, b = _total(ds, r.column), _total(other, r.other_column)
                diff = abs(a - b)
                tol = Decimal(r.tolerance)
                if diff > tol:
                    issues.append(Issue(code=IssueCode.CONTROL_MISMATCH, severity=sev, step_id=step.id,
                                        column=r.column,
                                        params={"rule": "sum_equals", "expected": f"{b:f}", "actual": f"{a:f}",
                                                "difference": f"{diff:f}"}))
    return StepOutput(ds.with_df(ds.df), issues, details)


OPERATION = Operation("validate", ValidateStep, infer, run)
