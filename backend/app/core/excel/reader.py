"""Lectura segura de .xlsx: hoja, encabezado y columnas explícitos (ADR-0012, ADR-0009).

Solo valores cacheados (data_only=True); nunca se evalúan fórmulas ni se ejecutan macros.
Los identificadores se tratan como texto: un 00123 textual conserva sus ceros; un número
nativo entero 123 se lee como "123" (los ceros ya se perdieron en el Excel de origen).
"""

from __future__ import annotations

import logging
import math
import re
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, localcontext
from pathlib import Path

import polars as pl
from openpyxl import load_workbook

from ..dataset import FILE_SHIFT, ROW_COL, ColumnType, Dataset, Schema, empty_dataset, polars_dtype
from ..issues import Issue, IssueCode, IssueDetail, Severity
from ..normalizers import normalize_value
from ..recipes.schema import ColumnSpec, InputSpec
from ..types import (
    FileValidationStatus,
    InputFileReport,
    Limits,
    Period,
    status_from_issues,
)
from .checks import check_container

log = logging.getLogger("pianoflow.core.reader")

INT64_MAX = 2**63 - 1
_INT_RE = re.compile(r"[+-]?[0-9]+")
_DEC_RE = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)")

Converted = tuple[object | None, str | None]  # (valor, razón de invalidez)


def norm_header(v: object) -> str:
    return " ".join(str(v).split()).casefold()


def _is_blank(v: object) -> bool:
    return v is None or (isinstance(v, str) and v.strip() == "")


def base_schema(spec: InputSpec) -> Schema:
    return {c.name: ColumnType(c.type, (c.scale or 0) if c.type == "decimal" else 0) for c in spec.columns}


def input_schema(spec: InputSpec) -> Schema:
    """Esquema canónico de la entrada, incluida la columna de origen de `multiple.source_column`."""
    out = base_schema(spec)
    if spec.multiple is not None and spec.multiple.source_column:
        out[spec.multiple.source_column] = ColumnType("string")
    return out


def make_converter(col: ColumnSpec) -> Callable[[object], Converted]:
    names = col.normalize

    def to_string(v: object) -> Converted:
        if v is None:
            return None, None
        if isinstance(v, bool):
            return None, "type"
        if isinstance(v, str):
            s: str | None = v
        elif isinstance(v, int):
            s = str(v)
        elif isinstance(v, float):
            if not math.isfinite(v):
                return None, "type"
            s = str(int(v)) if v.is_integer() else repr(v)
        elif isinstance(v, datetime):
            s = v.date().isoformat()
        elif isinstance(v, date):
            s = v.isoformat()
        else:
            return None, "type"
        out = normalize_value(s, names) if names else s
        return (None if names and out == "" else out), None

    def to_integer(v: object) -> Converted:
        if _is_blank(v):
            return None, None
        if isinstance(v, bool):
            return None, "type"
        if isinstance(v, int):
            n = v
        elif isinstance(v, float):
            if not math.isfinite(v) or not v.is_integer():
                return None, "type"
            n = int(v)
        elif isinstance(v, str):
            s = v.strip()
            if not _INT_RE.fullmatch(s):
                return None, "type"
            n = int(s)
        else:
            return None, "type"
        if abs(n) > INT64_MAX:
            return None, "type"
        return n, None

    scale = col.scale or 0
    dec_sep = col.decimal_separator
    thou = col.thousands_separator

    def to_decimal(v: object) -> Converted:
        if _is_blank(v):
            return None, None
        if isinstance(v, bool):
            return None, "type"
        with localcontext() as ctx:
            ctx.prec = 60
            if isinstance(v, int):
                d = Decimal(v)
            elif isinstance(v, float):
                if not math.isfinite(v):
                    return None, "type"
                d = Decimal(repr(v))
            elif isinstance(v, str):
                s = v.strip()
                if thou:
                    s = s.replace(thou, "")
                if dec_sep == ",":
                    s = s.replace(",", ".")
                if not _DEC_RE.fullmatch(s):
                    return None, "type"
                d = Decimal(s)
            else:
                return None, "type"
            scaled = d.scaleb(scale)
            if scaled != scaled.to_integral_value():
                return None, "scale_exceeded"
            n = int(scaled)
        if abs(n) > INT64_MAX:
            return None, "type"
        return n, None

    formats = list(col.date_formats)

    def to_date(v: object) -> Converted:
        if _is_blank(v):
            return None, None
        if isinstance(v, datetime):
            return v.date(), None
        if isinstance(v, date):
            return v, None
        if isinstance(v, str):
            found: set[date] = set()
            s = v.strip()
            for fmt in formats:
                try:
                    found.add(datetime.strptime(s, fmt).date())
                except ValueError:
                    continue
            if len(found) == 1:
                return next(iter(found)), None
            return None, "ambiguous_date" if found else "type"
        return None, "type"

    return {"string": to_string, "integer": to_integer, "decimal": to_decimal, "date": to_date}[col.type]


@dataclass
class ReadOutcome:
    dataset: Dataset | None
    report: InputFileReport
    details: list[IssueDetail] = field(default_factory=list)


def _fail(spec: InputSpec, issues: list[Issue], **extra: object) -> ReadOutcome:
    report = InputFileReport(
        input_id=spec.id, status=FileValidationStatus.INVALID, issues=issues, **extra  # type: ignore[arg-type]
    )
    return ReadOutcome(None, report)


def _blocking(code: IssueCode, spec: InputSpec, **params: object) -> list[Issue]:
    return [Issue(code=code, severity=Severity.BLOCKING, input_id=spec.id, params=params)]  # type: ignore[arg-type]


def read_input(
    spec: InputSpec,
    path: Path,
    limits: Limits,
    max_rows: int | None = None,
    key_columns: frozenset[str] = frozenset(),
) -> ReadOutcome:
    """Lee y valida un archivo contra su InputSpec. No lanza por problemas del archivo."""
    max_rows = min(max_rows, limits.max_rows_per_input) if max_rows else limits.max_rows_per_input
    container = check_container(path, limits, spec.id)
    if container:
        return _fail(spec, container)
    try:
        wb = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    except Exception:
        return _fail(spec, _blocking(IssueCode.FILE_CORRUPT, spec))
    try:
        return _read_workbook(wb, spec, limits, max_rows, key_columns)
    except MemoryError:
        raise
    except Exception as exc:
        log.warning("lectura fallida input=%s tipo=%s", spec.id, type(exc).__name__)
        return _fail(spec, _blocking(IssueCode.FILE_CORRUPT, spec))
    finally:
        wb.close()


def _read_workbook(wb, spec: InputSpec, limits: Limits, max_rows: int, key_columns: frozenset[str]) -> ReadOutcome:
    if len(wb.sheetnames) > limits.max_sheets:
        return _fail(
            spec,
            _blocking(IssueCode.TOO_MANY_SHEETS, spec, limit=limits.max_sheets, actual=len(wb.sheetnames)),
        )
    sheets = list(wb.worksheets)
    visible = [s for s in sheets if s.sheet_state == "visible"]
    ws = None
    if isinstance(spec.sheet, int):
        ws = visible[spec.sheet] if spec.sheet < len(visible) else None
    else:
        wanted = spec.sheet.strip()
        ws = next((s for s in sheets if s.title.strip() == wanted), None)
    if ws is None:
        return _fail(
            spec,
            _blocking(
                IssueCode.SHEET_NOT_FOUND,
                spec,
                expected=str(spec.sheet),
                available=[s.title for s in visible],
            ),
        )
    ws.reset_dimensions()
    rows = ws.iter_rows(values_only=True)

    header: tuple | None = None
    for rn, row in enumerate(rows, start=1):
        if rn == spec.header_row:
            header = row
            break
    sheet_name = ws.title
    if header is None or all(_is_blank(c) for c in header):
        return _fail(
            spec, _blocking(IssueCode.HEADER_NOT_FOUND, spec, header_row=spec.header_row), sheet_name=sheet_name
        )
    header_texts = [(i, str(c).strip()) for i, c in enumerate(header) if not _is_blank(c)]
    if len(header_texts) > limits.max_columns:
        return _fail(
            spec,
            _blocking(IssueCode.TOO_MANY_ROWS, spec, limit=limits.max_columns, kind="columns"),
            sheet_name=sheet_name,
        )
    index: dict[str, int] = {}
    for i, text in header_texts:
        index.setdefault(norm_header(text), i)
    wanted_headers = {c.name: norm_header(c.source_header) for c in spec.columns}
    # Solo nombres que coinciden con la receta; nunca texto libre de celdas (PII).
    detected = [c.source_header for c in spec.columns if wanted_headers[c.name] in index]
    unrecognized = len({norm_header(t) for _, t in header_texts} - set(wanted_headers.values()))
    if not any(h in index for h in wanted_headers.values()):
        return _fail(
            spec,
            _blocking(IssueCode.HEADER_NOT_FOUND, spec, header_row=spec.header_row),
            sheet_name=sheet_name,
            detected_columns=detected,
            unrecognized_columns=unrecognized,
        )

    issues: list[Issue] = []
    missing_required = [c.source_header for c in spec.columns if c.required and wanted_headers[c.name] not in index]
    missing_optional = [c.source_header for c in spec.columns if not c.required and wanted_headers[c.name] not in index]
    if missing_required:
        issues.append(
            Issue(code=IssueCode.MISSING_COLUMNS, severity=Severity.BLOCKING, input_id=spec.id,
                  params={"columns": missing_required})
        )
        return _fail(spec, issues, sheet_name=sheet_name, detected_columns=detected,
            unrecognized_columns=unrecognized)
    if missing_optional:
        issues.append(
            Issue(code=IssueCode.MISSING_COLUMNS, severity=Severity.INFO, input_id=spec.id,
                  params={"columns": missing_optional})
        )

    converters = [(c, index.get(wanted_headers[c.name]), make_converter(c)) for c in spec.columns]
    values: dict[str, list] = {c.name: [] for c in spec.columns}
    row_numbers: list[int] = []
    problems: dict[tuple[str, str], list[int]] = defaultdict(list)  # (col, reason) -> filas
    problem_count: dict[tuple[str, str], int] = defaultdict(int)
    skipped = 0
    n_rows = 0
    details: list[IssueDetail] = []
    detail_cap = limits.max_issue_detail_rows

    for rn, row in enumerate(rows, start=spec.header_row + 1):
        if all(_is_blank(c) for c in row):
            skipped += 1
            continue
        n_rows += 1
        if n_rows > max_rows:
            return _fail(
                spec,
                _blocking(IssueCode.TOO_MANY_ROWS, spec, limit=max_rows),
                sheet_name=sheet_name,
                detected_columns=detected,
            unrecognized_columns=unrecognized,
            )
        row_numbers.append(rn)
        width = len(row)
        for col, idx, conv in converters:
            if idx is None:
                values[col.name].append(None)
                continue
            raw = row[idx] if idx < width else None
            val, reason = conv(raw)
            if reason is None and val is None and not col.allow_null:
                reason = "null_not_allowed"
            if reason:
                key = (col.name, reason)
                problem_count[key] += 1
                if not problems[key]:
                    problems[key].append(rn)
                if len(details) < detail_cap:
                    sev = Severity(col.on_invalid)
                    is_key = reason == "null_not_allowed" and col.name in key_columns
                    details.append(
                        IssueDetail(code=IssueCode.EMPTY_KEY_VALUES if is_key else IssueCode.INVALID_VALUES, severity=sev, source=spec.id, row=rn,
                                    column=col.name, reason=reason)
                    )
                val = None
            values[col.name].append(val)

    col_by_name = {c.name: c for c in spec.columns}
    for (cname, reason), cnt in problem_count.items():
        col = col_by_name[cname]
        params: dict = {"reason": reason, "expected_type": col.type}
        code = IssueCode.INVALID_VALUES
        if reason == "null_not_allowed" and cname in key_columns:
            code = IssueCode.EMPTY_KEY_VALUES
            params = {"keys": [cname]}
        issues.append(
            Issue(code=code, severity=Severity(col.on_invalid), input_id=spec.id,
                  column=cname, row_ref=problems[(cname, reason)][0], count=cnt, params=params)
        )
    issues.sort(key=lambda i: (i.code.value, i.column or "", str(i.params.get("reason", ""))))

    if n_rows == 0:
        return _fail(
            spec,
            [*_blocking(IssueCode.EMPTY_FILE, spec), *issues],
            sheet_name=sheet_name,
            detected_columns=detected,
            unrecognized_columns=unrecognized,
            row_count=0,
            empty_rows_skipped=skipped,
        )

    schema = base_schema(spec)
    series = {ROW_COL: pl.Series(ROW_COL, row_numbers, dtype=pl.Int64())}
    for c in spec.columns:
        series[c.name] = pl.Series(c.name, values[c.name], dtype=polars_dtype(schema[c.name]))
    ds = Dataset(pl.DataFrame(series), schema, origin=spec.id)

    period = None
    if spec.period_column:
        pcol = spec.period_column
        bad = any(k[0] == pcol for k in problem_count)
        dates = [d for d in values.get(pcol, []) if d is not None]
        if not bad and dates:
            period = Period(date_from=min(dates), date_to=max(dates))

    blocking = any(i.severity == Severity.BLOCKING for i in issues)
    report = InputFileReport(
        input_id=spec.id,
        status=status_from_issues(issues),
        sheet_name=sheet_name,
        row_count=n_rows,
        empty_rows_skipped=skipped,
        detected_columns=detected,
            unrecognized_columns=unrecognized,
        period=period,
        issues=issues,
    )
    return ReadOutcome(None if blocking else ds, report, details)


def missing_dataset(spec: InputSpec) -> Dataset:
    """Dataset vacío para una entrada opcional no cargada."""
    return empty_dataset(input_schema(spec), spec.id)


def read_input_files(
    spec: InputSpec,
    paths: list[Path],
    limits: Limits,
    max_rows: int | None = None,
    key_columns: frozenset[str] = frozenset(),
) -> ReadOutcome:
    """Lee 1..max_files archivos de una misma entrada y los apila en el orden dado (ADR-0015 §1.3).

    Cada archivo se valida por separado; si alguno es inválido, toda la entrada queda bloqueada y los
    issues llevan `file_index` (base 1). Entradas no múltiples aceptan un solo archivo.
    """
    max_files = spec.multiple.max_files if spec.multiple else 1
    if len(paths) > max_files:
        return _fail(spec, _blocking(IssueCode.TOO_MANY_FILES, spec, limit=max_files, actual=len(paths)))
    if spec.multiple is None:
        return read_input(spec, paths[0], limits, max_rows, key_columns)

    cap = min(max_rows, limits.max_rows_per_input) if max_rows else limits.max_rows_per_input
    outcomes: list[ReadOutcome] = []
    issues: list[Issue] = []
    details: list[IssueDetail] = []
    total = 0
    for k, path in enumerate(paths, start=1):
        remaining = cap - total  # presupuesto de filas: no se leen los archivos siguientes si se agotó
        if remaining <= 0:
            issues.append(Issue(code=IssueCode.TOO_MANY_ROWS, severity=Severity.BLOCKING, input_id=spec.id,
                                file_index=k, params={"limit": cap}))
            break
        o = read_input(spec, path, limits, remaining, key_columns)
        outcomes.append(o)
        issues += [i.model_copy(update={"file_index": k}) for i in o.report.issues]
        details += [d.model_copy(update={"file_index": k}) for d in o.details]
        total += o.report.row_count or 0
        if any(i.code == IssueCode.TOO_MANY_ROWS and i.params.get("kind") != "columns" for i in o.report.issues):
            issues = [i.model_copy(update={"params": {**i.params, "limit": cap}})
                      if i.code == IssueCode.TOO_MANY_ROWS and i.file_index == k else i for i in issues]
            break
    reports = [o.report for o in outcomes]
    periods = [r.period for r in reports]
    period = None
    if reports and len(reports) == len(paths) and all(p is not None for p in periods):
        period = Period(date_from=min(p.date_from for p in periods if p), date_to=max(p.date_to for p in periods if p))
    first = reports[0] if reports else InputFileReport(input_id=spec.id, status=FileValidationStatus.INVALID)
    blocking = any(i.severity == Severity.BLOCKING for i in issues)
    report = InputFileReport(
        input_id=spec.id,
        status=status_from_issues(issues),
        sheet_name=first.sheet_name,
        row_count=None if len(reports) < len(paths) or any(r.row_count is None for r in reports) else total,
        empty_rows_skipped=sum(r.empty_rows_skipped for r in reports),
        detected_columns=first.detected_columns,
        unrecognized_columns=max((r.unrecognized_columns for r in reports), default=0),
        period=period,
        issues=issues,
    )
    if blocking:
        return ReadOutcome(None, report, details)
    frames = []
    for k, o in enumerate(outcomes, start=1):
        assert o.dataset is not None
        df = o.dataset.df.with_columns(pl.col(ROW_COL) + (k << FILE_SHIFT))
        if spec.multiple.source_column:
            df = df.with_columns(pl.lit(str(k), dtype=pl.String()).alias(spec.multiple.source_column))
        frames.append(df)
    return ReadOutcome(Dataset(pl.concat(frames, how="vertical"), input_schema(spec), origin=spec.id), report, details)
