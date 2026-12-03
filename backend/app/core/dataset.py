"""Dataset interno: DataFrame de Polars + esquema canónico.

Decisión (ADR-0009, anexo): las columnas `decimal` se guardan como enteros escalados
(Int64 = valor * 10**scale). Evita float64 y las limitaciones de pl.Decimal en
agregaciones y casts; los cálculos que redondean usan decimal.Decimal de Python.

La columna oculta `__row` conserva el nº de fila Excel de origen (trazabilidad de
issues); `origin` indica a qué entrada pertenece ese número.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, localcontext

import polars as pl

ROW_COL = "__row"

# Codificación de `__row` (Int64): nº de fila Excel en los 32 bits bajos; `file_index` (base 1) en los bits
# 32..39 cuando la entrada es múltiple; `slot` (base 1) en los bits 40+ cuando el dataset apila varias
# fuentes (union) y `origin` es una tupla de ids. Filas simples (< 2**32) no cambian.
FILE_SHIFT = 32
SLOT_SHIFT = 40
_ROW_MASK = (1 << FILE_SHIFT) - 1
_FILE_MASK = (1 << (SLOT_SHIFT - FILE_SHIFT)) - 1


def encode_row(row: int, file_index: int | None = None, slot: int | None = None) -> int:
    return row | ((file_index or 0) << FILE_SHIFT) | ((slot or 0) << SLOT_SHIFT)


def decode_row(v: int) -> tuple[int, int | None, int | None]:
    """-> (fila Excel, file_index | None, slot | None)."""
    return (v & _ROW_MASK, ((v >> FILE_SHIFT) & _FILE_MASK) or None, (v >> SLOT_SHIFT) or None)


@dataclass(frozen=True)
class ColumnType:
    kind: str  # string | integer | decimal | date
    scale: int = 0


Schema = dict[str, ColumnType]


def polars_dtype(t: ColumnType) -> pl.DataType:
    if t.kind == "string":
        return pl.String()
    if t.kind == "date":
        return pl.Date()
    return pl.Int64()


@dataclass(frozen=True)
class Dataset:
    df: pl.DataFrame
    schema: Schema
    origin: str | tuple[str, ...] | None = None  # entrada a la que refiere __row (tupla = por slot)
    meta: dict[str, object] = field(default_factory=dict)

    @property
    def height(self) -> int:
        return self.df.height

    def with_df(
        self, df: pl.DataFrame, schema: Schema | None = None, origin: str | tuple[str, ...] | None = None
    ) -> Dataset:
        return Dataset(df, self.schema if schema is None else schema, origin or self.origin)


def empty_dataset(schema: Schema, origin: str | None) -> Dataset:
    cols = {ROW_COL: pl.Series(ROW_COL, [], dtype=pl.Int64())}
    for name, t in schema.items():
        cols[name] = pl.Series(name, [], dtype=polars_dtype(t))
    return Dataset(pl.DataFrame(cols), schema, origin)


def to_decimal(scaled: int, scale: int) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = 60
        return Decimal(scaled).scaleb(-scale)


def format_decimal(scaled: int, scale: int) -> str:
    return f"{to_decimal(scaled, scale):.{scale}f}"
