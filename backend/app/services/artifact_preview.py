"""Vista paginada del Excel generado, con valores y formatos básicos en español."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, localcontext
from itertools import islice
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from .errors import ApiError

MAX_COLUMNS = 200
MAX_CELL_CHARS = 500
_NUMBER_FORMAT = re.compile(r"(#,##)?0(?:\.(0+))?(%)?")


def _display(cell) -> str:
    value = cell.value
    if value is None:
        return ""
    if isinstance(value, (date, datetime)):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, bool):
        return "Sí" if value else "No"
    if isinstance(value, (int, float, Decimal)):
        spec = _NUMBER_FORMAT.fullmatch(cell.number_format or "")
        if spec:
            decimals = len(spec[2] or "")
            number = Decimal(str(value))
            if number.is_finite():
                with localcontext() as ctx:
                    ctx.prec = max(50, number.adjusted() + decimals + 10)
                    if spec[3]:
                        number *= 100
                    number = number.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)
                    text = format(number, f"{',' if spec[1] else ''}.{decimals}f")
                text = text.translate(str.maketrans({",": ".", ".": ","}))
                return text + (" %" if spec[3] else "")
        return str(value).replace(".", ",")
    return str(value)


def read_preview(path: Path, *, sheet: str | None, offset: int, page_size: int) -> dict:
    """Solo lee artefactos ya autorizados. No evalúa fórmulas ni modifica el libro."""
    wb = None
    try:
        wb = load_workbook(path, read_only=True, data_only=True, keep_links=False)
        names = [ws.title for ws in wb.worksheets]
        if not names:
            raise ApiError(422, "PREVIEW_UNAVAILABLE")
        chosen = sheet if sheet is not None else names[0]
        if chosen not in names:
            raise ApiError(422, "SHEET_NOT_FOUND")
        ws = wb[chosen]
        ws.reset_dimensions()
        iterator = ws.iter_rows(max_col=MAX_COLUMNS + 1)
        try:
            header = next(iterator, ())
            # No fijar max_row: el lector rellenaría filas vacías después del fin del libro.
            page = list(islice(iterator, offset, offset + page_size + 1))
        finally:
            iterator.close()
        has_more = len(page) > page_size
        page = page[:page_size]
        all_rows = [header, *page]
        truncated_columns = any(len(row) > MAX_COLUMNS and row[MAX_COLUMNS].value is not None for row in all_rows)
        width = max((n + 1 for row in all_rows for n, cell in enumerate(row[:MAX_COLUMNS])
                     if cell.value is not None), default=0)
        truncated_cells = False

        def display(cell) -> str:
            nonlocal truncated_cells
            text = _display(cell)
            if len(text) > MAX_CELL_CHARS:
                truncated_cells = True
                return text[:MAX_CELL_CHARS] + "…"
            return text

        columns = [display(header[n]) if n < len(header) and header[n].value is not None
                   else f"Columna {get_column_letter(n + 1)}" for n in range(width)]
        rows = [[display(cell) for cell in row[:width]] for row in page]
        return {"sheets": names, "sheet": chosen, "columns": columns, "rows": rows,
                "offset": offset, "page_size": page_size, "has_more": has_more,
                "truncated_columns": truncated_columns, "truncated_cells": truncated_cells}
    except ApiError:
        raise
    except Exception:
        # No exponer mensajes del lector: pueden incluir datos o rutas del archivo.
        raise ApiError(422, "PREVIEW_UNAVAILABLE") from None
    finally:
        if wb is not None:
            wb.close()
