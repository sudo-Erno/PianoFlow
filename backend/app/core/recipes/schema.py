"""Modelos pydantic de la receta (recipe-spec.md, schema_version 1.0).

Todo objeto rechaza campos desconocidos. No hay expresiones libres: los únicos
cálculos posibles son el árbol `expr` con operadores de la allowlist.
"""

from __future__ import annotations

import re
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    PlainValidator,
    field_validator,
    model_serializer,
    model_validator,
)

from ..normalizers import NormSpec, parse_normalizer

Normalizer = Annotated[
    NormSpec,
    PlainValidator(parse_normalizer),
    PlainSerializer(lambda v: v.to_json(), return_type=str | dict, when_used="always"),
]  # ADR-0016 §2: string u objeto {fn, ...}
DateFormat = Literal["%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y", "%Y%m%d"]
NumberFormat = Literal["0", "#,##0", "#,##0.00", "0.00", "0.00%", "dd/mm/yyyy", "@"]
ColType = Literal["string", "integer", "decimal", "date"]

ID_PATTERN = r"^[a-z][a-z0-9_]{1,31}$"
COL_PATTERN = r"^[a-z][a-z0-9_]{0,62}$"
NO_CTRL = r"^[^\x00-\x1f\x7f]*$"  # sin caracteres de control (openpyxl los rechaza al escribir)
DECIMAL_LITERAL = r"^[+-]?\d+(\.\d+)?$"

Id = Annotated[str, Field(pattern=ID_PATTERN)]
Col = Annotated[str, Field(pattern=COL_PATTERN)]


class _M(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)


class FunctionalValidation(_M):
    status: Literal["pending", "approved"]
    note: str = Field(max_length=500, pattern=NO_CTRL)


class Numeric(_M):
    rounding: Literal["half_up", "half_even"]


class RecipeLimits(_M):
    max_rows: int | None = Field(default=None, ge=1)


class ColumnSpec(_M):
    name: Col
    header: str | None = Field(default=None, max_length=100, pattern=NO_CTRL)
    type: ColType
    required: bool
    allow_null: bool = True
    on_invalid: Literal["blocking", "warning"] = "blocking"
    normalize: list[Normalizer] = Field(default_factory=list)
    scale: int | None = Field(default=None, ge=0, le=10)
    decimal_separator: Literal[",", "."] | None = None
    thousands_separator: Literal[".", ",", ""] = ""
    date_formats: list[DateFormat] = Field(default_factory=list)

    @model_validator(mode="after")
    def _coherent(self) -> ColumnSpec:
        if self.normalize and self.type != "string":
            raise ValueError("normalize solo aplica a columnas string")
        if self.type == "decimal":
            if self.scale is None or self.decimal_separator is None:
                raise ValueError("decimal requiere scale y decimal_separator")
            if self.thousands_separator == self.decimal_separator:
                raise ValueError("thousands_separator debe diferir de decimal_separator")
        if self.type == "date" and not self.date_formats:
            raise ValueError("date requiere date_formats")
        return self

    @property
    def source_header(self) -> str:
        return self.header if self.header is not None else self.name


class MultipleSpec(_M):
    """La entrada acepta de 1 a `max_files` archivos con la misma estructura (ADR-0015 §1.3)."""

    max_files: int = Field(ge=1, le=50)
    source_column: Col | None = None


class InputSpec(_M):
    id: Id
    label: str = Field(max_length=60, pattern=NO_CTRL)
    help: str = Field(max_length=300, pattern=NO_CTRL)
    example_filename: str | None = Field(default=None, max_length=120, pattern=NO_CTRL)
    required: bool
    formats: list[Literal["xlsx"]]
    sheet: str | int
    header_row: int = Field(ge=1)
    period_column: Col | None = None
    columns: list[ColumnSpec] = Field(min_length=1, max_length=200)
    multiple: MultipleSpec | None = None

    @field_validator("sheet")
    @classmethod
    def _sheet(cls, v: str | int) -> str | int:
        if isinstance(v, bool) or (isinstance(v, int) and v < 0):
            raise ValueError("sheet debe ser un nombre o un índice >= 0")
        if isinstance(v, str) and (len(v) > 100 or re.search(r"[\x00-\x1f\x7f]", v)):
            raise ValueError("el nombre de la hoja no puede tener caracteres de control ni superar 100 caracteres")
        return v

    @field_validator("formats")
    @classmethod
    def _formats(cls, v: list[str]) -> list[str]:
        if v != ["xlsx"]:
            raise ValueError('formats debe ser ["xlsx"]')
        return v


# ---------------------------------------------------------------- steps


class _Step(_M):
    id: Id
    label: str | None = Field(default=None, min_length=1, max_length=60, pattern=NO_CTRL)
    description: str | None = Field(default=None, max_length=200, pattern=NO_CTRL)


class SelectStep(_Step):
    op: Literal["select"]
    input: Id
    columns: list[Col] = Field(min_length=1)


class RenameStep(_Step):
    op: Literal["rename"]
    input: Id
    mapping: dict[Col, Col] = Field(min_length=1)


class NormalizeStep(_Step):
    op: Literal["normalize"]
    input: Id
    columns: dict[Col, list[Normalizer]] = Field(min_length=1)
    into: dict[Col, Col] | None = Field(default=None, min_length=1)  # col -> columna nueva (ADR-0016 §3)


class Condition(_M):
    column: Col
    op: Literal["eq", "ne", "gt", "gte", "lt", "lte", "in", "not_null", "is_null"]
    value: str | int | None = None
    values: list[str | int] | None = Field(default=None, min_length=1, max_length=500)
    value_column: Col | None = None  # ADR-0018: comparar contra otra columna de la misma fila

    @field_validator("value")
    @classmethod
    def _no_bool(cls, v: str | int | None) -> str | int | None:
        if isinstance(v, bool):
            raise ValueError("value no puede ser booleano")
        return v

    @model_validator(mode="after")
    def _shape(self) -> Condition:
        if self.value_column is not None:
            if self.op in ("not_null", "is_null", "in") or self.value is not None or self.values is not None:
                raise ValueError("value_column solo con eq/ne/gt/gte/lt/lte y sin value ni values")
            return self
        if self.op in ("not_null", "is_null"):
            if self.value is not None or self.values is not None:
                raise ValueError(f"{self.op} no lleva value ni values")
        elif self.op == "in":
            if self.values is None or self.value is not None:
                raise ValueError("in requiere values (y no value)")
        elif self.value is None or self.values is not None:
            raise ValueError(f"{self.op} requiere value (y no values)")
        return self


class FilterStep(_Step):
    op: Literal["filter"]
    input: Id
    match: Literal["all", "any"]
    conditions: list[Condition] = Field(min_length=1)
    reason: str = Field(min_length=1, max_length=200, pattern=NO_CTRL)


class JoinKey(_M):
    """Par de columnas de cruce. La limpieza puede conservarse también en el resultado."""

    left: Col
    right: Col
    compare: list[Normalizer] | None = Field(default=None, min_length=1, max_length=10)
    apply_to_result: bool = False

    @model_validator(mode="after")
    def _result_requires_cleaning(self) -> JoinKey:
        if self.apply_to_result and not self.compare:
            raise ValueError("Para aplicar la limpieza al resultado, elegí al menos una limpieza de la clave.")
        return self

    @model_serializer(mode="plain")
    def _ser(self) -> Any:
        if self.left == self.right and not self.compare:
            return self.left  # forma compacta: mismo nombre en ambos lados
        d: dict[str, Any] = {"left": self.left, "right": self.right}
        if self.compare:
            d["compare"] = [n.to_json() for n in self.compare]
            if self.apply_to_result:
                d["apply_to_result"] = True
        return d


def _key_pair(v: Any) -> Any:
    return {"left": v, "right": v} if isinstance(v, str) else v


class JoinStep(_Step):
    op: Literal["join"]
    left: Id
    right: Id
    on: list[Annotated[JoinKey, BeforeValidator(_key_pair)]] = Field(min_length=1, max_length=5)
    how: Literal["inner", "left"]
    cardinality: Literal["1:1", "1:N", "N:1"]
    on_unmatched: Literal["report", "error"]
    on_duplicate_key: Literal["report", "error"]
    right_columns: list[Col] | None = None

    @property
    def left_keys(self) -> list[str]:
        return [k.left for k in self.on]

    @property
    def right_keys(self) -> list[str]:
        return [k.right for k in self.on]


class Measure(_M):
    fn: Literal["sum", "count", "min", "max", "mean"]
    field: Col | None = None
    as_: Col = Field(alias="as")
    scale: int | None = Field(default=None, ge=0, le=10)

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True, populate_by_name=True)


class UnionStep(_Step):
    op: Literal["union"]
    inputs: list[Id] = Field(min_length=2, max_length=10)
    source_column: Col | None = None


class AggregateStep(_Step):
    op: Literal["aggregate"]
    input: Id
    group_by: list[Col]
    measures: list[Measure] = Field(min_length=1)


class DeduplicateStep(_Step):
    op: Literal["deduplicate"]
    input: Id
    keys: list[Col] = Field(min_length=1)
    keep: Literal["first", "none"]
    report: Literal["warning", "info"]


class ColumnRef(_M):
    column: Col


class ValueLit(_M):
    value: str = Field(pattern=DECIMAL_LITERAL)


class BinExpr(_M):
    op: Literal["add", "sub", "mul", "div"]
    args: list[Operand] = Field(min_length=2, max_length=2)


class RoundExpr(_M):
    op: Literal["round"]
    decimals: int = Field(ge=0, le=10)
    mode: Literal["half_up", "half_even"] | None = None
    args: list[Operand] = Field(min_length=1, max_length=1)


Operand = ColumnRef | ValueLit | BinExpr | RoundExpr
BinExpr.model_rebuild()
RoundExpr.model_rebuild()


class CalculateStep(_Step):
    op: Literal["calculate"]
    input: Id
    column: Col
    type: Literal["decimal", "integer"]
    scale: int | None = Field(default=None, ge=0, le=10)
    replace: bool = False
    expr: BinExpr | RoundExpr


class ConstantStep(_Step):
    """ADR-0018: agrega una columna con el mismo valor fijo en todas las filas."""

    op: Literal["constant"]
    input: Id
    column: Col
    type: Literal["string", "integer", "decimal", "date"]
    scale: int | None = Field(default=None, ge=0, le=10)
    value: str | int = Field()

    @field_validator("value")
    @classmethod
    def _no_bool(cls, v: str | int) -> str | int:
        if isinstance(v, bool):
            raise ValueError("value no puede ser booleano")
        if isinstance(v, str) and (len(v) > 200 or not re.match(NO_CTRL, v)):
            raise ValueError("value: hasta 200 caracteres, sin caracteres de control")
        return v


class FillNullStep(_Step):
    """ADR-0018: completa los vacíos (nulos) de columnas elegidas con un valor fijo. No elimina filas."""

    op: Literal["fill_null"]
    input: Id
    values: dict[Col, str | int] = Field(min_length=1, max_length=50)


class RuleNotNull(_M):
    rule: Literal["not_null"]
    columns: list[Col] = Field(min_length=1)


class RuleUnique(_M):
    rule: Literal["unique"]
    columns: list[Col] = Field(min_length=1)


class RuleRowCountEquals(_M):
    rule: Literal["row_count_equals"]
    other_dataset: Id


class RuleSumEquals(_M):
    rule: Literal["sum_equals"]
    column: Col
    other_dataset: Id
    other_column: Col
    tolerance: str = Field(default="0", pattern=r"^\d+(\.\d+)?$")


Rule = Annotated[
    RuleNotNull | RuleUnique | RuleRowCountEquals | RuleSumEquals, Field(discriminator="rule")
]


class ValidateStep(_Step):
    op: Literal["validate"]
    input: Id
    severity: Literal["warning", "blocking"]
    rules: list[Rule] = Field(min_length=1)


Step = Annotated[
    SelectStep
    | RenameStep
    | NormalizeStep
    | FilterStep
    | JoinStep
    | UnionStep
    | AggregateStep
    | DeduplicateStep
    | CalculateStep
    | ConstantStep
    | FillNullStep
    | ValidateStep,
    Field(discriminator="op"),
]


# -------------------------------------------------------------- outputs


class OutputColumn(_M):
    source: Col
    header: str = Field(min_length=1, max_length=100, pattern=NO_CTRL)
    number_format: NumberFormat | None = None
    normalize: list[Normalizer] = Field(default_factory=list)


class OutputSheet(_M):
    dataset: Id
    sheet_name: str = Field(min_length=1, max_length=31, pattern=r"^[^\[\]:*?/\\\x00-\x1f\x7f]+$")
    columns: list[OutputColumn] = Field(min_length=1)
    sort_by: list[Col] | None = Field(default=None, min_length=1, max_length=5)  # ascendente, nulos al final

    @field_validator("sheet_name")
    @classmethod
    def _sheet_name_ok(cls, n: str) -> str:
        if n.casefold() == "history":
            raise ValueError("«History» es un nombre reservado por Excel; elegí otro nombre de hoja")
        if n.startswith("'") or n.endswith("'"):
            raise ValueError("el nombre de la hoja no puede empezar ni terminar con apóstrofo")
        return n


class OutputSpec(_M):
    file_basename: str = Field(pattern=r"^[a-z0-9_]{3,60}$")
    null_label: str = Field(default="Sin dato", max_length=40, pattern=NO_CTRL)
    sheets: list[OutputSheet] = Field(min_length=1, max_length=10)


class Summary(_M):
    processed_input: Id
    match_step: Id | None = None
    match_steps: list[Id] | None = Field(default=None, min_length=1, max_length=10)

    @model_validator(mode="after")
    def _one_form(self) -> Summary:
        if self.match_step is not None and self.match_steps is not None:
            raise ValueError("usá match_steps o match_step, no ambos")
        return self

    @property
    def joins_reported(self) -> list[str]:
        if self.match_steps is not None:
            return list(self.match_steps)
        return [self.match_step] if self.match_step is not None else []


class Recipe(_M):
    schema_version: Literal["1.0"]
    recipe_id: str = Field(pattern=r"^[a-z][a-z0-9_]{2,63}$")
    version: int = Field(ge=1)
    display_name: str = Field(min_length=3, max_length=80, pattern=NO_CTRL)
    description: str = Field(max_length=200, pattern=NO_CTRL)
    sector: str = Field(pattern=r"^[a-z][a-z0-9_]{1,63}$")
    functional_validation: FunctionalValidation
    numeric: Numeric
    limits: RecipeLimits | None = None
    inputs: list[InputSpec] = Field(min_length=1, max_length=10)
    steps: list[Step] = Field(min_length=1, max_length=50)
    outputs: OutputSpec
    summary: Summary

    def input_spec(self, input_id: str) -> InputSpec:
        for i in self.inputs:
            if i.id == input_id:
                return i
        raise KeyError(input_id)
