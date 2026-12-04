"""Escritura de report.xlsx e issues.xlsx (ADR-0012: strings siempre como texto).

Determinismo: las propiedades del libro usan `executed_at` (RunContext) y, tras guardar,
el ZIP se reescribe con fechas fijas para que el mismo contenido dé los mismos bytes.
"""

from __future__ import annotations

import os
import re
import zipfile
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from decimal import Decimal, localcontext
from pathlib import Path
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill

from ..dataset import Dataset
from ..issues import Issue, IssueCode, IssueDetail, Severity
from ..messages import SEVERITY_LABELS, describe_detail_reason, describe_issue
from ..normalizers import normalize_value
from ..recipes.schema import Recipe
from ..types import Metrics, RunContext, RunStatus

_HEADER_FONT = Font(bold=True, color="FFFFFF")
_HEADER_FILL = PatternFill("solid", fgColor="1F3864")
_FIXED_DT = (2000, 1, 1, 0, 0, 0)

STATUS_LABELS = {
    RunStatus.SUCCEEDED: "Terminó sin observaciones (requiere revisión del resultado)",
    RunStatus.SUCCEEDED_WITH_WARNINGS: "Terminó con observaciones",
    RunStatus.FAILED: "No se pudo procesar",
}


def _naive_utc(dt: datetime) -> datetime:
    return dt.astimezone(UTC).replace(tzinfo=None)


def _finalize(wb: Workbook, path: Path, ctx: RunContext) -> None:
    wb.properties.creator = "PianoFlow"
    wb.properties.lastModifiedBy = "PianoFlow"
    wb.properties.created = _naive_utc(ctx.executed_at)
    wb.properties.modified = _naive_utc(ctx.executed_at)
    wb.save(path)
    _normalize_zip(path, _naive_utc(ctx.executed_at))


def _normalize_zip(path: Path, modified: datetime) -> None:
    # openpyxl pisa `modified` con la hora de guardado: se fija al instante de ejecución (determinismo)
    tmp = path.with_suffix(".tmp")
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            zi = zipfile.ZipInfo(info.filename, _FIXED_DT)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o600 << 16
            data = src.read(info)
            if info.filename == "docProps/core.xml":
                stamp = modified.strftime("%Y-%m-%dT%H:%M:%SZ").encode()
                data = re.sub(rb"(<dcterms:modified[^>]*>)[^<]*(</dcterms:modified>)", rb"\g<1>" + stamp + rb"\g<2>", data)
            dst.writestr(zi, data)
    os.replace(tmp, path)


def _text_cell(ws, value: str, *, header: bool = False, fmt: str | None = None):
    c = WriteOnlyCell(ws, value=value)
    c.data_type = "s"  # nunca fórmula, aunque empiece con = + - @
    if header:
        c.font, c.fill = _HEADER_FONT, _HEADER_FILL
        c.alignment = Alignment(wrap_text=True, vertical="center")
    if fmt:
        c.number_format = fmt
    return c


def _default_format(kind: str, scale: int) -> str | None:
    if kind == "date":
        return "dd/mm/yyyy"
    if kind == "decimal":
        return "0" if scale == 0 else "0." + "0" * scale
    if kind == "integer":
        return "0"
    return None


def write_report(path: Path, recipe: Recipe, datasets: Mapping[str, Dataset], ctx: RunContext,
                 issues: list[Issue] | None = None) -> dict[str, int]:
    """Escribe report.xlsx; devuelve filas por hoja."""
    wb = Workbook(write_only=True)
    counts: dict[str, int] = {}
    out = recipe.outputs
    for sheet in out.sheets:
        ds = datasets[sheet.dataset]
        if sheet.sort_by:  # orden estable y determinista
            ds = ds.with_df(ds.df.sort(list(sheet.sort_by), nulls_last=True, maintain_order=True))
        ws = wb.create_sheet(sheet.sheet_name)
        ws.freeze_panes = "A2"
        for i, col in enumerate(sheet.columns):
            letter = chr(ord("A") + i) if i < 26 else None
            if letter:
                ws.column_dimensions[letter].width = min(max(len(col.header) + 4, 14), 40)
        ws.append([_text_cell(ws, c.header, header=True) for c in sheet.columns])
        lists = [ds.df[c.source].to_list() for c in sheet.columns]
        for n, col in enumerate(sheet.columns):
            if not col.normalize:
                continue
            before = lists[n]
            # Cada columna de salida recibe su propia copia. No se alteran cruces ni otras hojas.
            lists[n] = [None if (value := normalize_value(v, col.normalize)) == "" else value for v in before]
            emptied = sum(b not in (None, "") and a is None for b, a in zip(before, lists[n], strict=True))
            if emptied and issues is not None:
                issues.append(Issue(code=IssueCode.INVALID_VALUES, severity=Severity.WARNING, column=col.header,
                                    count=emptied, params={"reason": "emptied_by_normalize", "sheet": sheet.sheet_name,
                                                          "phase": "output"}))
        types = [ds.schema[c.source] for c in sheet.columns]
        fmts = [c.number_format or _default_format(t.kind, t.scale) for c, t in zip(sheet.columns, types, strict=True)]
        for r in range(ds.height):
            cells = []
            for lst, t, fmt in zip(lists, types, fmts, strict=True):
                v = lst[r]
                if t.kind == "string":
                    cells.append(_text_cell(ws, out.null_label if v is None else v, fmt=fmt))
                    continue
                if v is None:
                    cells.append(None)
                    continue
                if t.kind == "decimal":
                    with localcontext() as lc:
                        lc.prec = 60
                        v = Decimal(v).scaleb(-t.scale)
                assert isinstance(v, (int, Decimal, date))
                cell = WriteOnlyCell(ws, value=v)
                if fmt:
                    cell.number_format = fmt
                cells.append(cell)
            ws.append(cells)
        counts[sheet.sheet_name] = ds.height
    _finalize(wb, path, ctx)
    return counts


def _row(ws, values: Sequence[object], *, header: bool = False) -> None:
    cells = []
    for v in values:
        if isinstance(v, str):
            cells.append(_text_cell(ws, v, header=header))
        else:
            cells.append(v)
    ws.append(cells)


def write_issues(
    path: Path,
    recipe: Recipe,
    ctx: RunContext,
    status: RunStatus,
    input_hashes: Mapping[str, str],
    metrics: Metrics | None,
    issues: Sequence[Issue],
    details: Sequence[IssueDetail],
    truncated: int,
) -> None:
    labels = {i.id: i.label for i in recipe.inputs}
    labels.update({st.id: st.label for st in recipe.steps if st.label})
    wb = Workbook(write_only=True)
    tz = ZoneInfo(ctx.timezone)

    ws = wb.create_sheet("Resumen")
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 70
    ws.column_dimensions["C"].width = 14
    _row(ws, ["Concepto", "Valor"], header=True)
    _row(ws, ["Proceso", recipe.display_name])
    _row(ws, ["Versión de la receta", str(recipe.version)])
    _row(ws, ["Fecha de ejecución", ctx.executed_at.astimezone(tz).strftime("%d/%m/%Y %H:%M")])
    _row(ws, ["ID de ejecución", ctx.execution_id or "-"])
    _row(ws, ["Estado", STATUS_LABELS[status]])
    if recipe.functional_validation.status == "pending":
        _row(ws, ["Validación funcional", "PENDIENTE_VALIDACIÓN_FUNCIONAL: " + recipe.functional_validation.note])
    n_block = sum(1 for i in issues if i.severity.value == "blocking")
    n_warn = sum(1 for i in issues if i.severity.value == "warning")
    _row(ws, ["Bloqueos", str(n_block)])
    _row(ws, ["Advertencias", str(n_warn)])
    if truncated:
        _row(ws, ["Aviso", f"El detalle se limitó: {truncated} casos adicionales no se listan en la hoja Detalle."])
    ws.append([])
    _row(ws, ["Archivo", "SHA-256", "Filas"], header=True)
    for inp in recipe.inputs:
        rows = metrics.input_rows.get(inp.id) if metrics else None
        _row(ws, [inp.label, input_hashes.get(inp.id, "-"), "-" if rows is None else rows])
    if metrics:
        ws.append([])
        h = metrics.headline
        _row(ws, ["Métrica", "Valor"], header=True)
        for label, val in (
            ("Registros procesados", h.processed),
            ("Emparejados", h.matched),
            ("Sin coincidencia", h.unmatched),
            ("Con clave duplicada", h.duplicates),
            ("Excluidos", h.excluded),
        ):
            _row(ws, [label, "-" if val is None else val])

    ws = wb.create_sheet("Observaciones")
    for letter, w in zip("ABCDEFG", (14, 80, 28, 24, 10, 12, 24), strict=True):
        ws.column_dimensions[letter].width = w
    _row(ws, ["Severidad", "Descripción", "Archivo / paso", "Columna", "Cantidad", "Primera fila", "Código"],
         header=True)
    for i in issues:
        where = labels.get(i.input_id, i.input_id) if i.input_id else labels.get(i.step_id or "", i.step_id or "")
        _row(ws, [SEVERITY_LABELS[i.severity], describe_issue(i, labels), where or "", i.column or "", i.count,
                  i.row_ref if i.row_ref is not None else "", i.code.value])

    ws = wb.create_sheet("Detalle")
    for letter, w in zip("ABCDEFG", (14, 34, 10, 12, 24, 44, 24), strict=True):
        ws.column_dimensions[letter].width = w
    _row(ws, ["Severidad", "Fuente / paso", "Archivo", "Fila Excel", "Columna", "Motivo", "Código"], header=True)
    for d in details:
        where = labels.get(d.source, d.source) if d.source else ""
        if d.step_id:
            step = labels.get(d.step_id, d.step_id)
            where = f"{where} / {step}" if where else step
        _row(ws, [SEVERITY_LABELS[d.severity], where, d.file_index if d.file_index is not None else "",
                  d.row if d.row is not None else "", d.column or "",
                  describe_detail_reason(d.code.value, d.reason), d.code.value])
    _finalize(wb, path, ctx)
