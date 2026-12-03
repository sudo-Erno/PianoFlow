"""Almacén local de binarios (ADR-0006): keys generadas por el servidor, escritura atómica, 0700/0600."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

_KEY_RE = re.compile(r"^(uploads|artifacts)/[0-9a-f\-]{36}(/[a-z]+)?(\.[a-z0-9]{1,5})?$")


class FileTooLargeError(Exception):
    pass


@dataclass(frozen=True)
class StoredFile:
    key: str
    sha256: str
    size_bytes: int


class LocalFileStorage:
    def __init__(self, base_dir: Path) -> None:
        self.base = Path(base_dir).resolve()
        for sub in ("", "uploads", "artifacts", "tmp"):
            d = self.base / sub
            d.mkdir(parents=True, exist_ok=True)
            os.chmod(d, 0o700)

    def path_for(self, key: str) -> Path:
        if not _KEY_RE.match(key):
            raise ValueError("storage key inválida")
        p = (self.base / key).resolve()
        if not p.is_relative_to(self.base):
            raise ValueError("storage key fuera del directorio base")
        return p

    def new_upload_key(self, ext: str) -> str:
        return f"uploads/{uuid.uuid4()}{ext}"

    def put_stream(self, read: Callable[[int], bytes], max_bytes: int, key: str) -> StoredFile:
        """Copia en streaming; corta apenas se supera `max_bytes` (no deja nada guardado)."""
        dest = self.path_for(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(dest.name + ".part")
        h = hashlib.sha256()
        total = 0
        try:
            fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "wb") as out:
                while chunk := read(1024 * 1024):
                    total += len(chunk)
                    if total > max_bytes:
                        raise FileTooLargeError
                    h.update(chunk)
                    out.write(chunk)
            os.replace(part, dest)
        except BaseException:
            part.unlink(missing_ok=True)
            raise
        return StoredFile(key, h.hexdigest(), total)

    def adopt(self, src: Path, key: str) -> StoredFile:
        """Mueve un archivo generado por el motor (mismo filesystem) al almacén."""
        dest = self.path_for(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        h = hashlib.sha256()
        with open(src, "rb") as f:
            while chunk := f.read(1024 * 1024):
                h.update(chunk)
        size = src.stat().st_size
        shutil.move(str(src), dest)
        os.chmod(dest, 0o600)
        return StoredFile(key, h.hexdigest(), size)

    def exists(self, key: str) -> bool:
        return self.path_for(key).is_file()

    def delete(self, key: str) -> None:
        self.path_for(key).unlink(missing_ok=True)

    def delete_prefix_dir(self, rel_dir: str) -> None:
        d = (self.base / rel_dir).resolve()
        if d.is_relative_to(self.base) and d != self.base:
            shutil.rmtree(d, ignore_errors=True)

    def tmp_dir(self, name: str) -> Path:
        d = self.base / "tmp" / name
        d.mkdir(parents=True, exist_ok=False)
        os.chmod(d, 0o700)
        return d
