from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.orm import Session

from ...runtime import Runtime
from ...schemas.requests import ExecutionCreateRequest
from ...services import executions as svc
from ...services.artifact_preview import read_preview
from ...services.errors import ApiError
from ...services.identity import CurrentUser
from ...services.naming import content_disposition, to_local_iso
from ..deps import current_user, get_db, get_queue, get_runtime

router = APIRouter(tags=["ejecuciones"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _uuid_or_404(value: str, code: str) -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise ApiError(404, code) from None


@router.post("/executions")
def create_execution(body: ExecutionCreateRequest, user: CurrentUser = Depends(current_user),
                     db: Session = Depends(get_db), rt: Runtime = Depends(get_runtime), queue=Depends(get_queue)):
    ex, created = svc.create_execution(
        db, rt, queue, user, recipe_key=body.recipe_id, version=body.recipe_version, uploads=body.uploads,
        idempotency_key=str(uuid.UUID(body.idempotency_key)), mode=body.mode)
    db.refresh(ex)
    payload = {"execution_id": ex.id, "status": "queued" if created else ex.status,
               "created_at": to_local_iso(ex.created_at)}
    return JSONResponse(payload, status_code=202 if created else 200,
                        headers={"Location": f"/api/v1/executions/{ex.id}"})


@router.get("/executions")
def list_executions(status: str | None = None, recipe_id: str | None = Query(None, max_length=64),
                    mode: str = Query("run", max_length=8), page_size: int = Query(20, ge=1, le=100), cursor: str | None = Query(None, max_length=200),
                    user: CurrentUser = Depends(current_user), db: Session = Depends(get_db),
                    rt: Runtime = Depends(get_runtime)):
    return svc.list_executions(db, rt, user, status=status, recipe_id=recipe_id, page_size=page_size, cursor=cursor,
                               mode=mode)


@router.get("/executions/{execution_id}")
def get_execution(execution_id: str, response: Response, user: CurrentUser = Depends(current_user),
                  db: Session = Depends(get_db), rt: Runtime = Depends(get_runtime)):
    ex = svc.get_visible(db, rt, user, _uuid_or_404(execution_id, "EXECUTION_NOT_FOUND"))
    if ex.status in svc.ACTIVE:
        response.headers["Retry-After"] = "2"
    return svc.serialize_execution(db, ex)


@router.get("/executions/{execution_id}/artifacts/{artifact_id}")
def download_artifact(execution_id: str, artifact_id: str, user: CurrentUser = Depends(current_user),
                      db: Session = Depends(get_db), rt: Runtime = Depends(get_runtime)):
    eid = _uuid_or_404(execution_id, "EXECUTION_NOT_FOUND")
    aid = _uuid_or_404(artifact_id, "ARTIFACT_NOT_FOUND")
    _art, name, path = svc.get_artifact(db, rt, user, eid, aid)
    return FileResponse(path, media_type=XLSX, headers={
        "Content-Disposition": content_disposition(name), "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff"})


@router.get("/executions/{execution_id}/artifacts/{artifact_id}/preview")
def preview_artifact(
    execution_id: str, artifact_id: str, response: Response,
    sheet: str | None = Query(None, max_length=100),
    offset: int = Query(0, ge=0, le=1_000_000),
    page_size: int = Query(50, ge=1, le=100),
    user: CurrentUser = Depends(current_user), db: Session = Depends(get_db),
    rt: Runtime = Depends(get_runtime),
):
    eid = _uuid_or_404(execution_id, "EXECUTION_NOT_FOUND")
    aid = _uuid_or_404(artifact_id, "ARTIFACT_NOT_FOUND")
    art, _name, path = svc.get_artifact(db, rt, user, eid, aid, audit_download=False)
    with rt.validation_sem:
        preview = read_preview(path, sheet=sheet, offset=offset, page_size=page_size)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return {"artifact_id": art.id, "kind": art.kind, **preview}
