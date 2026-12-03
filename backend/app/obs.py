"""Correlación y logging sin PII: solo ids técnicos, códigos y recuentos."""

from __future__ import annotations

import contextvars
import logging

correlation_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("correlation_id", default=None)

logger = logging.getLogger("pianoflow")


def current_correlation_id() -> str | None:
    return correlation_id_var.get()


class SafeExceptionFilter(logging.Filter):
    """Descarta mensaje y traza de excepciones (pueden contener datos de celdas); deja tipo + correlation_id."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.exc_info and record.exc_info[0] is not None:
            etype = record.exc_info[0].__name__
            record.msg = f"Excepción no controlada tipo={etype} cid={correlation_id_var.get() or '-'}"
            record.args = ()
            record.exc_info = None
            record.exc_text = None
            record.stack_info = None
        return True


def install_log_filters() -> None:
    for name in ("uvicorn", "uvicorn.error", "starlette", "fastapi", "pianoflow"):
        lg = logging.getLogger(name)
        if not any(isinstance(f, SafeExceptionFilter) for f in lg.filters):
            lg.addFilter(SafeExceptionFilter())
