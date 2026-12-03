"""Chequeos del contenedor XLSX antes de abrirlo con openpyxl (ADR-0012)."""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

from ..issues import Issue, IssueCode, Severity
from ..types import Limits

OLE_SIGNATURE = bytes.fromhex("D0CF11E0A1B11AE1")
_RATIO_MIN_BYTES = 256 * 1024  # el ratio solo es relevante en entradas no triviales
_CHUNK = 1024 * 1024
_CT_MAX_BYTES = 1024 * 1024


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _blocking(code: IssueCode, input_id: str | None, **params: str | int) -> list[Issue]:
    return [Issue(code=code, severity=Severity.BLOCKING, input_id=input_id, params=dict(params))]


def check_container(path: Path, limits: Limits, input_id: str | None = None) -> list[Issue]:
    """Devuelve issues bloqueantes (lista vacía si el contenedor es aceptable).

    Orden: bytes, extensión, firma, entradas ZIP, tamaño descomprimido, ratio, macros,
    content-types. Corta en el primer problema.
    """
    try:
        size = path.stat().st_size
    except OSError:
        return _blocking(IssueCode.FILE_CORRUPT, input_id)
    if size > limits.max_file_bytes:
        return _blocking(IssueCode.FILE_TOO_LARGE, input_id, reason="bytes", limit=limits.max_file_bytes)
    if path.suffix.lower() != ".xlsx":
        reason = "macro" if path.suffix.lower() in (".xlsm", ".xltm", ".xlam") else "extension"
        if reason == "macro":
            return _blocking(IssueCode.FILE_HAS_MACROS, input_id)
        return _blocking(IssueCode.FILE_NOT_XLSX, input_id, reason="extension")
    try:
        with path.open("rb") as fh:
            head = fh.read(8)
    except OSError:
        return _blocking(IssueCode.FILE_CORRUPT, input_id)
    if head == OLE_SIGNATURE:
        return _blocking(IssueCode.FILE_NOT_XLSX, input_id, reason="encrypted")
    if not zipfile.is_zipfile(path):
        # Firma ZIP local presente pero sin directorio central: exportación truncada/dañada.
        if head.startswith(b"PK\x03\x04"):
            return _blocking(IssueCode.FILE_CORRUPT, input_id)
        return _blocking(IssueCode.FILE_NOT_XLSX, input_id, reason="not_zip")
    try:
        with zipfile.ZipFile(path) as zf:
            infos = zf.infolist()
            if len(infos) > limits.max_zip_entries:
                return _blocking(
                    IssueCode.FILE_TOO_LARGE, input_id, reason="zip_entries", limit=limits.max_zip_entries
                )
            if any(i.flag_bits & 0x1 for i in infos):
                return _blocking(IssueCode.FILE_NOT_XLSX, input_id, reason="encrypted")
            total = sum(i.file_size for i in infos)
            if total > limits.max_uncompressed_bytes:
                return _blocking(
                    IssueCode.FILE_TOO_LARGE, input_id, reason="uncompressed", limit=limits.max_uncompressed_bytes
                )
            for i in infos:
                if i.file_size > limits.max_entry_uncompressed_bytes:
                    return _blocking(
                        IssueCode.FILE_TOO_LARGE, input_id, reason="zip_entry",
                        limit=limits.max_entry_uncompressed_bytes,
                    )
            for i in infos:
                if i.file_size >= _RATIO_MIN_BYTES and (
                    i.compress_size == 0 or i.file_size / i.compress_size > limits.max_compression_ratio
                ):
                    return _blocking(
                        IssueCode.FILE_TOO_LARGE,
                        input_id,
                        reason="compression_ratio",
                        limit=limits.max_compression_ratio,
                    )
            names = {i.filename.lower() for i in infos}
            if "xl/vbaproject.bin" in names:
                return _blocking(IssueCode.FILE_HAS_MACROS, input_id)
            if "[content_types].xml" not in names:
                return _blocking(IssueCode.FILE_NOT_XLSX, input_id, reason="not_spreadsheet")
            ct_info = next(i for i in infos if i.filename.lower() == "[content_types].xml")
            if ct_info.file_size > _CT_MAX_BYTES:
                return _blocking(IssueCode.FILE_CORRUPT, input_id)
            content_types = zf.read(ct_info).lower()
            if b"macroenabled" in content_types or b"vbaproject" in content_types:
                return _blocking(IssueCode.FILE_HAS_MACROS, input_id)
            if b"spreadsheetml.sheet.main+xml" not in content_types:
                return _blocking(IssueCode.FILE_NOT_XLSX, input_id, reason="not_spreadsheet")
            # Conteo de bytes reales al descomprimir (los tamaños declarados pueden mentir).
            actual_total = 0
            for i in infos:
                actual = 0
                with zf.open(i) as fh:
                    while chunk := fh.read(_CHUNK):
                        actual += len(chunk)
                        actual_total += len(chunk)
                        if actual > limits.max_entry_uncompressed_bytes:
                            return _blocking(IssueCode.FILE_TOO_LARGE, input_id, reason="zip_entry",
                                             limit=limits.max_entry_uncompressed_bytes)
                        if actual_total > limits.max_uncompressed_bytes:
                            return _blocking(IssueCode.FILE_TOO_LARGE, input_id, reason="uncompressed",
                                             limit=limits.max_uncompressed_bytes)
    except (zipfile.BadZipFile, OSError, EOFError, NotImplementedError, RuntimeError):
        return _blocking(IssueCode.FILE_CORRUPT, input_id)
    return []
