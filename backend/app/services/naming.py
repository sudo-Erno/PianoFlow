"""Nombres de descarga (docs/ux-flow.md §7). Los arma el backend."""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from urllib.parse import quote
from zoneinfo import ZoneInfo

AR = ZoneInfo("America/Argentina/Buenos_Aires")


def slug(text: str) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", t.lower()).strip("_") or "proceso"


def period_token(p_from: date | None, p_to: date | None) -> str | None:
    if p_from is None or p_to is None:
        return None
    if p_from == p_to:
        return p_from.strftime("%Y%m%d")
    return f"{p_from:%Y%m%d}_a_{p_to:%Y%m%d}"


def artifact_filename(
    basename: str, kind: str, finished_at: datetime, p_from: date | None, p_to: date | None
) -> str:
    parts = [slug(basename)]
    if (tok := period_token(p_from, p_to)) is not None:
        parts.append(tok)
    parts.append(finished_at.astimezone(AR).strftime("%Y%m%d-%H%M"))
    parts.append("reporte" if kind == "report" else "inconsistencias")
    return "_".join(parts) + ".xlsx"


def content_disposition(filename: str) -> str:
    ascii_name = re.sub(r'[^A-Za-z0-9._-]', "_", filename)
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"


def to_local_iso(dt: datetime | None) -> str | None:
    return dt.astimezone(AR).isoformat() if dt else None
