"""Inspección de muestras para el editor: temporal, acotada y sin persistir celdas."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from ..core import Limits
from ..core.excel.checks import check_container
from ..core.excel.reader import norm_header
from ..runtime import Runtime
from .errors import ApiError
from .identity import CurrentUser
from .uploads import sanitize_filename, storage_ext

PREVIEW_ROWS = 5


def _preview(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, (date, datetime)):
        return value.strftime("%d/%m/%Y")
    return str(value)[:120]


def inspect_excel(
    rt: Runtime, user: CurrentUser, *, filename: str | None, read: Callable[[int], bytes],
    sheet: str | None = None, header_row: int | None = None,
) -> dict:
    if not user.can_author:
        raise ApiError(403, "FORBIDDEN")
    limits = Limits(max_file_bytes=rt.settings.max_upload_bytes, max_rows_per_input=rt.settings.max_rows)
    clean_name = sanitize_filename(filename)
    # No se crea un Upload ni se usan nombres/rutas elegidos por el cliente.
    with rt.validation_sem, TemporaryDirectory(prefix="pianoflow-inspect-") as folder:
        path = Path(folder) / ("sample" + storage_ext(clean_name))
        total = 0
        with path.open("wb") as out:
            while chunk := read(min(1024 * 1024, limits.max_file_bytes - total + 1)):
                total += len(chunk)
                if total > limits.max_file_bytes:
                    raise ApiError(413, "FILE_TOO_LARGE")
                out.write(chunk)
        if issues := check_container(path, limits):
            issue = issues[0]
            raise ApiError(422, issue.code.value, [{"field": "file", **issue.params}])

        wb = None
        try:
            wb = load_workbook(path, read_only=True, data_only=True, keep_links=False)
            if len(wb.worksheets) > limits.max_sheets:
                raise ApiError(422, "TOO_MANY_SHEETS")
            result = {
                "filename": clean_name,
                "sheets": [{"name": ws.title, "index": n, "hidden": ws.sheet_state != "visible"}
                           for n, ws in enumerate(wb.worksheets)],
                "sheet": sheet, "header_row": header_row, "columns": [], "blank_headers": [],
            }
            if sheet is None:
                return result
            if sheet not in wb.sheetnames:
                raise ApiError(422, "SHEET_NOT_FOUND", [{"field": "sheet", "sheet": sheet}])
            if header_row is None:
                return result
            if not 1 <= header_row <= limits.max_rows_per_input:
                raise ApiError(422, "HEADER_NOT_FOUND")
            ws = wb[sheet]
            # No confiar en dimensiones declaradas: el lector recorre el XML con límites explícitos.
            ws.reset_dimensions()
            rows = list(ws.iter_rows(min_row=header_row, max_row=header_row + PREVIEW_ROWS,
                                     max_col=16_384, values_only=True))
            if not rows:
                raise ApiError(422, "HEADER_NOT_FOUND")
            headers = rows[0]
            if any(v is not None and str(v).strip() for v in headers[limits.max_columns:]):
                raise ApiError(422, "TOO_MANY_COLUMNS")
            headers = headers[:limits.max_columns]
            normalized = Counter(norm_header(v) for v in headers if v is not None and str(v).strip())
            last = max((n for n, v in enumerate(headers) if v is not None and str(v).strip()), default=-1)
            for n in range(last + 1):
                value = headers[n]
                letter = get_column_letter(n + 1)
                if value is None or not str(value).strip():
                    result["blank_headers"].append(letter)
                    continue
                header = str(value)
                reason = None
                if normalized[norm_header(value)] > 1:
                    reason = "duplicate"
                elif len(header) > 100 or re.search(r"[\x00-\x1f\x7f]", header):
                    reason = "invalid"
                result["columns"].append({
                    "header": header, "letter": letter, "selectable": reason is None, "reason": reason,
                    "sample": [_preview(row[n]) for row in rows[1:]],
                })
            return result
        except ApiError:
            raise
        except Exception:
            # Nunca devolver mensajes de openpyxl/XML, que pueden incluir contenido del libro.
            raise ApiError(422, "FILE_CORRUPT") from None
        finally:
            if wb is not None:
                wb.close()
