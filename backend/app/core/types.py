"""Tipos públicos del motor (contrato con backend-api; ver docs/architecture.md §4.2)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from .issues import Issue, Severity


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Limits(_Model):
    max_file_bytes: int = 20 * 1024 * 1024
    max_uncompressed_bytes: int = 200 * 1024 * 1024
    max_compression_ratio: int = 100
    max_entry_uncompressed_bytes: int = 50 * 1024 * 1024
    max_zip_entries: int = 10_000
    max_sheets: int = 20
    max_rows_per_input: int = 200_000
    max_total_rows: int = 1_000_000  # tope de filas de cualquier dataset intermedio (union/join)
    max_columns: int = 200
    max_issue_detail_rows: int = 100_000


class Period(_Model):
    date_from: date
    date_to: date


class FileValidationStatus(StrEnum):
    VALID = "valid"
    VALID_WITH_WARNINGS = "valid_with_warnings"
    INVALID = "invalid"


class InputFileReport(_Model):
    input_id: str
    status: FileValidationStatus
    sheet_name: str | None = None
    row_count: int | None = None
    empty_rows_skipped: int = 0
    detected_columns: list[str] = Field(default_factory=list)  # solo encabezados que coinciden con la receta
    unrecognized_columns: int = 0
    period: Period | None = None
    issues: list[Issue] = Field(default_factory=list)


class InputValidationReport(_Model):
    recipe_id: str
    recipe_version: int
    status: FileValidationStatus
    files: dict[str, InputFileReport]
    issues: list[Issue] = Field(default_factory=list)


class RunContext(_Model):
    executed_at: datetime
    execution_id: str | None = None
    timezone: str = "America/Argentina/Buenos_Aires"

    @staticmethod
    def now() -> RunContext:
        return RunContext(executed_at=datetime.now(UTC))


class RunStatus(StrEnum):
    SUCCEEDED = "succeeded"
    SUCCEEDED_WITH_WARNINGS = "succeeded_with_warnings"
    FAILED = "failed"


class JoinStats(_Model):
    left_rows: int
    right_rows: int
    output_rows: int
    matched_left_rows: int
    unmatched_left_rows: int
    unmatched_right_rows: int
    null_key_rows: int
    duplicate_key_rows: int


class JoinMetric(_Model):
    """Métricas de un cruce informado (summary.match_steps), ADR-0015 §1.4."""

    step_id: str
    label: str  # label del step o, si falta, su id
    left_rows: int
    right_rows: int
    output_rows: int
    matched: int
    unmatched_left: int
    unmatched_right: int
    null_key_rows: int
    duplicates_excluded: int  # filas con clave repetida que no se usaron para emparejar


class Headline(_Model):
    processed: int | None = None
    matched: int | None = None
    unmatched: int | None = None
    duplicates: int | None = None
    excluded: int = 0
    output_rows: dict[str, int] = Field(default_factory=dict)


class Metrics(_Model):
    input_rows: dict[str, int]
    step_rows: dict[str, int]
    joins: list[JoinMetric] = Field(default_factory=list)
    headline: Headline
    duration_ms: int = 0


class ArtifactKind(StrEnum):
    REPORT = "report"
    ISSUES = "issues"
    MANIFEST = "manifest"


class ArtifactFile(_Model):
    kind: ArtifactKind
    path: Path
    sha256: str
    size_bytes: int
    media_type: str


class RunResult(_Model):
    status: RunStatus
    recipe_id: str
    recipe_version: int
    input_hashes: dict[str, str]
    metrics: Metrics | None = None
    issues: list[Issue] = Field(default_factory=list)
    artifacts: list[ArtifactFile] = Field(default_factory=list)


def status_from_issues(issues: list[Issue]) -> FileValidationStatus:
    if any(i.severity == Severity.BLOCKING for i in issues):
        return FileValidationStatus.INVALID
    if any(i.severity == Severity.WARNING for i in issues):
        return FileValidationStatus.VALID_WITH_WARNINGS
    return FileValidationStatus.VALID
