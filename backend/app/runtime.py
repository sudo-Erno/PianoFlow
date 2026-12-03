"""Contenedor de dependencias de proceso (settings, DB, storage). Lo comparten API y worker."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from .db import make_engine, make_session_factory
from .settings import Settings, get_settings
from .storage import LocalFileStorage


@dataclass
class Runtime:
    settings: Settings
    engine: Engine
    session_factory: sessionmaker[Session]
    storage: LocalFileStorage
    validation_sem: threading.BoundedSemaphore = field(init=False)

    def __post_init__(self) -> None:
        self.validation_sem = threading.BoundedSemaphore(self.settings.upload_validation_concurrency)

    _user_locks: dict[str, threading.Lock] = field(default_factory=dict, init=False)
    _user_locks_guard: threading.Lock = field(default_factory=threading.Lock, init=False)

    def user_lock(self, user_id: str) -> threading.Lock:
        """Serializa 'contar cupo + insertar' por usuario dentro del proceso (SQLite/thread)."""
        with self._user_locks_guard:
            return self._user_locks.setdefault(user_id, threading.Lock())

    def dispose(self) -> None:
        self.engine.dispose()


def build_runtime(settings: Settings) -> Runtime:
    engine = make_engine(settings.database_url)
    return Runtime(settings, engine, make_session_factory(engine), LocalFileStorage(settings.storage_dir))


_default: Runtime | None = None
_lock = threading.Lock()


def get_default_runtime() -> Runtime:
    """Runtime construido desde el entorno (lo usa el worker RQ: `rq worker` solo tiene env vars)."""
    global _default
    with _lock:
        if _default is None:
            _default = build_runtime(get_settings())
        return _default


def set_default_runtime(rt: Runtime | None) -> None:
    global _default
    _default = rt
