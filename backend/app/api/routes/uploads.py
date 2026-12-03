from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from ...runtime import Runtime
from ...services import uploads as svc
from ...services.errors import ApiError
from ...services.identity import CurrentUser
from ..deps import current_user, get_db, get_runtime

router = APIRouter(tags=["cargas"])


@router.post("/uploads", status_code=201)
def create_upload(
    recipe_id: str = Form(..., max_length=64),
    input_id: str = Form(..., max_length=32),
    recipe_version: int | None = Form(None, ge=1),
    mode: Literal["test"] | None = Form(None),
    file: UploadFile = File(...),
    user: CurrentUser = Depends(current_user),
    db: Session = Depends(get_db),
    rt: Runtime = Depends(get_runtime),
):
    up = svc.create_upload(db, rt, user, recipe_key=recipe_id, recipe_version=recipe_version, input_id=input_id,
                           filename=file.filename, read=file.file.read, mode=mode)
    return JSONResponse(svc.serialize(up), status_code=201, headers={"Cache-Control": "no-store"})


@router.get("/uploads/{upload_id}")
def get_upload(upload_id: str, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    try:
        uuid.UUID(upload_id)
    except ValueError:
        raise ApiError(404, "UPLOAD_NOT_FOUND") from None
    return svc.serialize(svc.get_upload(db, user, upload_id))
