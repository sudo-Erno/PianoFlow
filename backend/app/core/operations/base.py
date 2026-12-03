"""Contrato común de las operaciones (allowlist) del motor."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal, localcontext
from typing import Any

import polars as pl

from ..dataset import ROW_COL, Dataset, Schema, decode_row
from ..issues import Issue, IssueCode, IssueDetail, Severity
from ..types import JoinStats


class StepError(Exception):
    """Error de definición de receta detectado al inferir el esquema de un step."""

    def __init__(self, code: str, message: str, path: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.path = path


@dataclass
class OpContext:
    datasets: Mapping[str, Dataset]
    rounding: str  # half_up | half_even
    detail_cap: int
    max_total_rows: int = 1_000_000


@dataclass
class StepOutput:
    dataset: Dataset
    issues: list[Issue] = field(default_factory=list)
    details: list[IssueDetail] = field(default_factory=list)
    join_stats: JoinStats | None = None
    excluded: int = 0
    duplicates: int = 0


InferFn = Callable[[Any, Mapping[str, Schema]], Schema]
RunFn = Callable[[Any, OpContext], StepOutput]


@dataclass(frozen=True)
class Operation:
    name: str
    step_model: type
    infer: InferFn
    run: RunFn


def require_dataset(schemas: Mapping[str, Schema], name: str, path: str) -> Schema:
    if name not in schemas:
        raise StepError("unknown_dataset", f"El dataset «{name}» no existe o se define después.", path)
    return schemas[name]


def require_columns(schema: Schema, columns: list[str], path: str) -> None:
    for i, c in enumerate(columns):
        if c not in schema:
            raise StepError("unknown_column", f"La columna «{c}» no existe en el dataset de entrada.", f"{path}[{i}]")


def first_row(df: pl.DataFrame) -> int | None:
    if ROW_COL not in df.columns or df.height == 0:
        return None
    v = df[ROW_COL].min()
    return int(v) if v is not None else None  # Issue decodifica file_index al construirse


def row_details(
    code: IssueCode,
    severity: Severity,
    df: pl.DataFrame,
    origin: str | tuple[str, ...] | None,
    step_id: str,
    cap: int,
    column: str | None = None,
    reason: str | None = None,
) -> list[IssueDetail]:
    """Detalle por fila (solo nº de fila de origen). Orden determinista por fila."""
    if ROW_COL not in df.columns:
        return []
    rows = sorted(int(r) for r in df[ROW_COL].drop_nulls().to_list())[:cap]
    return [
        IssueDetail(code=code, severity=severity, source=source_of(origin, r), step_id=step_id, row=r,
                    column=column, reason=reason)
        for r in rows
    ]


def source_of(origin: str | tuple[str, ...] | None, encoded_row: int) -> str | None:
    """Id de la entrada de una fila; las uniones guardan el slot en `__row`."""
    if isinstance(origin, tuple):
        slot = decode_row(encoded_row)[2]
        return origin[slot - 1] if slot else None
    return origin


def decimal_ctx() -> Any:
    ctx = localcontext()
    ctx.prec = 60
    return ctx


def parse_decimal_literal(text: str) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = 60
        return Decimal(text)
