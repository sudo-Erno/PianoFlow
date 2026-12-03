"""Auditoría append-only. `data` solo con ids, estados, códigos, hashes y recuentos (nunca celdas ni PII)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from ..models import AuditEvent
from ..obs import current_correlation_id


def audit(
    db: Session,
    event_type: str,
    entity_type: str,
    entity_id: str,
    *,
    actor_user_id: str | None = None,
    sector_id: str | None = None,
    data: dict[str, Any] | None = None,
    correlation_id: str | None = None,
) -> None:
    db.add(
        AuditEvent(
            event_type=event_type,
            entity_type=entity_type,
            entity_id=entity_id,
            actor_user_id=actor_user_id,
            sector_id=sector_id,
            data=data or {},
            correlation_id=correlation_id or current_correlation_id(),
        )
    )
