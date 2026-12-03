from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, Form, Header, Response, UploadFile
from sqlalchemy.orm import Session

from ...runtime import Runtime
from ...schemas.requests import NewVersionBody, RecipeDefinitionBody
from ...services import admin_recipes as svc
from ...services.excel_inspection import inspect_excel
from ...services.identity import CurrentUser
from ..deps import current_user, get_db, get_runtime

router = APIRouter(prefix="/admin/recipes", tags=["administración"])


def _etag(resp: Response, view: dict) -> dict:
    resp.headers["ETag"] = f'"{view["definition_sha256"]}"'
    resp.headers["Cache-Control"] = "no-store"
    return view


@router.get("")
def list_recipes(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    return svc.list_recipes(db, user)


@router.post("/validate")
def validate(body: RecipeDefinitionBody, user: CurrentUser = Depends(current_user),
             rt: Runtime = Depends(get_runtime)):
    return svc.validate_only(user, body.definition, rt.settings.max_active_uploads_per_user)


@router.post("/inspect-excel")
def inspect_sample(
    response: Response,
    file: UploadFile = File(...),
    sheet: str | None = Form(None, max_length=100),
    header_row: int | None = Form(None, ge=1),
    user: CurrentUser = Depends(current_user),
    rt: Runtime = Depends(get_runtime),
):
    response.headers["Cache-Control"] = "no-store"
    return inspect_excel(rt, user, filename=file.filename, read=file.file.read, sheet=sheet, header_row=header_row)


@router.post("", status_code=201)
def create(body: RecipeDefinitionBody, response: Response, user: CurrentUser = Depends(current_user),
           db: Session = Depends(get_db), rt: Runtime = Depends(get_runtime)):
    view = svc.create_recipe(db, rt, user, body.definition)
    response.headers["Location"] = f"/api/v1/admin/recipes/{view['recipe_id']}/versions/{view['version']}"
    return _etag(response, view)


@router.get("/{recipe_id}/versions/{version}")
def get_version(recipe_id: str, version: int, response: Response, user: CurrentUser = Depends(current_user),
                db: Session = Depends(get_db), rt: Runtime = Depends(get_runtime)):
    return _etag(response, svc.get_version(db, rt, user, recipe_id, version))


@router.put("/{recipe_id}/versions/{version}")
def update(recipe_id: str, version: int, body: RecipeDefinitionBody, response: Response,
           if_match: str | None = Header(None), user: CurrentUser = Depends(current_user),
           db: Session = Depends(get_db), rt: Runtime = Depends(get_runtime)):
    return _etag(response, svc.update_draft(db, rt, user, recipe_id, version, body.definition, if_match))


@router.post("/{recipe_id}/versions", status_code=201)
def new_version(recipe_id: str, response: Response, body: NewVersionBody | None = None,
                user: CurrentUser = Depends(current_user), db: Session = Depends(get_db),
                rt: Runtime = Depends(get_runtime)):
    view = svc.new_draft(db, rt, user, recipe_id, body.from_version if body else None)
    response.headers["Location"] = f"/api/v1/admin/recipes/{recipe_id}/versions/{view['version']}"
    return _etag(response, view)


@router.delete("/{recipe_id}/versions/{version}", status_code=204)
def discard(recipe_id: str, version: int, user: CurrentUser = Depends(current_user),
            db: Session = Depends(get_db), rt: Runtime = Depends(get_runtime)) -> Response:
    svc.discard_draft(db, rt, user, recipe_id, version)
    return Response(status_code=204)


@router.post("/{recipe_id}/versions/{version}/publish")
def publish(recipe_id: str, version: int, response: Response, user: CurrentUser = Depends(current_user),
            db: Session = Depends(get_db), rt: Runtime = Depends(get_runtime)) -> Any:
    return _etag(response, svc.publish(db, rt, user, recipe_id, version))


@router.post("/{recipe_id}/versions/{version}/retire")
def retire(recipe_id: str, version: int, response: Response, user: CurrentUser = Depends(current_user),
           db: Session = Depends(get_db), rt: Runtime = Depends(get_runtime)) -> Any:
    return _etag(response, svc.retire(db, rt, user, recipe_id, version))
