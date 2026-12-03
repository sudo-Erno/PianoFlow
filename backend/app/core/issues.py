"""Issues del motor: códigos estables (ADR-0011/0013), severidades y modelo."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .dataset import decode_row

Scalar = str | int | bool


class Severity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    BLOCKING = "blocking"


class IssueCode(StrEnum):
    # Archivo
    FILE_NOT_XLSX = "FILE_NOT_XLSX"
    FILE_TOO_LARGE = "FILE_TOO_LARGE"
    FILE_CORRUPT = "FILE_CORRUPT"
    FILE_HAS_MACROS = "FILE_HAS_MACROS"
    TOO_MANY_SHEETS = "TOO_MANY_SHEETS"
    TOO_MANY_ROWS = "TOO_MANY_ROWS"
    TOO_MANY_FILES = "TOO_MANY_FILES"
    SHEET_NOT_FOUND = "SHEET_NOT_FOUND"
    HEADER_NOT_FOUND = "HEADER_NOT_FOUND"
    MISSING_COLUMNS = "MISSING_COLUMNS"
    EMPTY_FILE = "EMPTY_FILE"
    INVALID_VALUES = "INVALID_VALUES"
    INPUT_MISSING = "INPUT_MISSING"
    # Datos / pasos
    EMPTY_KEY_VALUES = "EMPTY_KEY_VALUES"
    DUPLICATE_KEYS = "DUPLICATE_KEYS"
    UNMATCHED_ROWS = "UNMATCHED_ROWS"
    CARDINALITY_VIOLATION = "CARDINALITY_VIOLATION"
    ROWS_EXCLUDED = "ROWS_EXCLUDED"
    CONTROL_MISMATCH = "CONTROL_MISMATCH"
    # Los emite la API/worker, no el motor (ADR-0013); se mantienen para construir Issue.
    JOB_FAILED = "JOB_FAILED"
    EXECUTION_EXPIRED = "EXECUTION_EXPIRED"


def _decode(data: Any, key: str) -> Any:
    """Separa fila Excel y file_index si la fila viene codificada (ver dataset.encode_row)."""
    if isinstance(data, dict) and isinstance(data.get(key), int) and data[key] >= 1 << 32:
        row, file_index, _ = decode_row(data[key])
        data = {**data, key: row}
        if data.get("file_index") is None:
            data["file_index"] = file_index
    return data


class Issue(BaseModel):
    """Inconsistencia agregada. `params` nunca contiene valores de celdas."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: IssueCode
    severity: Severity
    input_id: str | None = None
    step_id: str | None = None
    column: str | None = None
    row_ref: int | None = None
    file_index: int | None = None  # base 1; solo en entradas con varios archivos
    count: int = Field(default=1, ge=1)
    params: dict[str, Scalar | list[Scalar]] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def _decode_row_ref(cls, data: Any) -> Any:
        return _decode(data, "row_ref")


class IssueDetail(BaseModel):
    """Una fila de la hoja `Detalle` de issues.xlsx. Sin valores de celdas."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: IssueCode
    severity: Severity
    source: str | None = None  # entrada a la que refiere `row` (nº de fila Excel)
    step_id: str | None = None
    row: int | None = None
    file_index: int | None = None
    column: str | None = None
    reason: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _decode_row(cls, data: Any) -> Any:
        return _decode(data, "row")


class DetailCollector:
    """Acumula detalles con tope (`Limits.max_issue_detail_rows`)."""

    def __init__(self, cap: int) -> None:
        self.cap = cap
        self.rows: list[IssueDetail] = []
        self.truncated = 0

    def add(self, detail: IssueDetail) -> None:
        if len(self.rows) < self.cap:
            self.rows.append(detail)
        else:
            self.truncated += 1

    def extend(self, details: list[IssueDetail]) -> None:
        for d in details:
            self.add(d)
