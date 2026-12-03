from __future__ import annotations

from collections.abc import Iterator

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import User
from ..runtime import Runtime
from ..services.errors import ApiError
from ..services.identity import CurrentUser


def get_runtime(request: Request) -> Runtime:
    return request.app.state.runtime


def get_queue(request: Request):
    return request.app.state.queue


def get_db(rt: Runtime = Depends(get_runtime)) -> Iterator[Session]:
    with rt.session_factory() as db:
        yield db


def current_user(request: Request, db: Session = Depends(get_db), rt: Runtime = Depends(get_runtime)) -> CurrentUser:
    """Identidad (ADR-0005). Solo existe el mecanismo dev; sector y rol salen de la DB, nunca del header."""
    if not rt.settings.dev_auth:
        raise ApiError(401, "UNAUTHENTICATED")  # SSO pendiente
    username = request.headers.get("X-Dev-User")
    if not username:
        raise ApiError(401, "UNAUTHENTICATED")
    u = db.scalar(select(User).where(User.username == username, User.is_active.is_(True)))
    if u is None:
        raise ApiError(401, "UNAUTHENTICATED")
    return CurrentUser(u.id, u.username, u.display_name, u.role, u.sector_id, u.sector.code, u.sector.name)
