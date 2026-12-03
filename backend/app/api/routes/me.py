from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...runtime import Runtime
from ...services.audit import audit
from ...services.identity import CurrentUser
from ..deps import current_user, get_db, get_runtime

router = APIRouter(tags=["identidad"])


@router.get("/me")
def me(user: CurrentUser = Depends(current_user), rt: Runtime = Depends(get_runtime), db: Session = Depends(get_db)):
    audit(db, "auth.dev_login", "user", user.id, actor_user_id=user.id, sector_id=user.sector_id, data={})
    db.commit()
    return {
        "user_id": user.id, "username": user.username, "display_name": user.display_name, "role": user.role,
        "sector": {"code": user.sector_code, "name": user.sector_name}, "permissions": user.permissions,
        "environment": rt.settings.env, "dev_auth": rt.settings.dev_auth,
    }
