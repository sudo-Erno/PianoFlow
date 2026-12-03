from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ...runtime import Runtime
from ...services import catalog
from ...services.identity import CurrentUser
from ..deps import current_user, get_db, get_runtime

router = APIRouter(tags=["recetas"])


@router.get("/recipes")
def list_recipes(q: str | None = Query(None, max_length=100), user: CurrentUser = Depends(current_user),
                 db: Session = Depends(get_db)):
    return {"items": catalog.list_recipes(db, user, q)}


@router.get("/recipes/{recipe_id}")
def get_recipe(recipe_id: str, version: int | None = Query(None, ge=1), user: CurrentUser = Depends(current_user),
               db: Session = Depends(get_db), rt: Runtime = Depends(get_runtime)):
    return catalog.recipe_detail(db, user, recipe_id, version, rt.settings)
