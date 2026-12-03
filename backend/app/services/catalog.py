from __future__ import annotations

import threading
import unicodedata
from collections import OrderedDict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core import Recipe as CoreRecipe
from ..core import load_recipe
from ..models import Execution, Recipe, RecipeVersion
from ..settings import Settings
from .errors import ApiError, not_found
from .identity import CurrentUser
from .naming import to_local_iso

_CACHE_MAX = 128
_cache: OrderedDict[tuple[str, str], CoreRecipe] = OrderedDict()  # LRU acotado
_cache_lock = threading.Lock()


def core_recipe(rv: RecipeVersion) -> CoreRecipe:
    key = (rv.id, rv.definition_sha256)
    with _cache_lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    recipe = load_recipe(rv.definition)
    with _cache_lock:
        _cache[key] = recipe
        while len(_cache) > _CACHE_MAX:
            _cache.popitem(last=False)
    return recipe


def _fold(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s.lower()) if not unicodedata.combining(c))


def sector_dict(user_or_sector: Any) -> dict[str, str]:
    return {"code": user_or_sector.code, "name": user_or_sector.name}


def published_version(db: Session, user: CurrentUser, recipe_key: str, version: int | None = None
                      ) -> tuple[Recipe, RecipeVersion]:
    """Receta visible (sector del usuario) y versión publicada. Si no: RECIPE_NOT_FOUND (anti-IDOR)."""
    rec = db.scalar(select(Recipe).where(Recipe.recipe_key == recipe_key, Recipe.sector_id == user.sector_id))
    if rec is None:
        raise not_found("RECIPE_NOT_FOUND")
    q = select(RecipeVersion).where(RecipeVersion.recipe_id == rec.id, RecipeVersion.status == "published")
    if version is not None:
        q = q.where(RecipeVersion.version == version)
    rv = db.scalar(q)
    if rv is None:
        raise not_found("RECIPE_NOT_FOUND")
    return rec, rv


def draft_version(db: Session, user: CurrentUser, recipe_key: str, version: int | None, lock: bool = False) -> tuple[Recipe, RecipeVersion]:
    """Draft de una receta del sector del admin (ejecuciones de prueba). Otro rol o sector: ver llamador/404."""
    rec = db.scalar(select(Recipe).where(Recipe.recipe_key == recipe_key, Recipe.sector_id == user.sector_id))
    if rec is None:
        raise not_found("RECIPE_NOT_FOUND")
    q = select(RecipeVersion).where(RecipeVersion.recipe_id == rec.id)
    q = q.where(RecipeVersion.version == version) if version is not None else q.where(RecipeVersion.status == "draft")
    if lock:  # serializa con descartar/publicar/editar (PostgreSQL)
        q = q.with_for_update().execution_options(populate_existing=True)
    rv = db.scalar(q)
    if rv is None:
        raise not_found("RECIPE_NOT_FOUND")
    if rv.status == "discarded":
        raise not_found("RECIPE_NOT_FOUND")
    if rv.status != "draft":  # probar solo vale para borradores (ADR-0015 §5.6)
        raise ApiError(409, "RECIPE_VERSION_MISMATCH")
    return rec, rv


def list_recipes(db: Session, user: CurrentUser, q: str | None) -> list[dict]:
    rows = db.execute(
        select(Recipe, RecipeVersion)
        .join(RecipeVersion, RecipeVersion.recipe_id == Recipe.id)
        .where(Recipe.sector_id == user.sector_id, RecipeVersion.status == "published")
        .order_by(Recipe.display_name)
    ).all()
    items = []
    needle = _fold(q.strip()) if q and q.strip() else None
    for rec, rv in rows:
        d = rv.definition
        if needle and needle not in _fold(d["display_name"]) and needle not in _fold(d.get("description", "")):
            continue
        last = db.scalar(
            select(Execution)
            .join(RecipeVersion, Execution.recipe_version_id == RecipeVersion.id)
            .where(Execution.owner_user_id == user.id, RecipeVersion.recipe_id == rec.id,
                    Execution.is_test.is_(False))
            .order_by(Execution.created_at.desc())
            .limit(1)
        )
        items.append({
            "recipe_id": rec.recipe_key,
            "version": rv.version,
            "display_name": d["display_name"],
            "description": d.get("description", ""),
            "sector": sector_dict(rec.sector),
            "functional_validation_status": d["functional_validation"]["status"],
            "input_count": len(d["inputs"]),
            "last_execution": None if last is None else {
                "execution_id": last.id, "status": last.status, "finished_at": to_local_iso(last.finished_at)},
        })
    return items


def operator_inputs_view(d: dict, max_upload_bytes: int) -> list[dict]:
    inputs = []
    for i in d["inputs"]:
        sheet = i["sheet"]
        mult = i.get("multiple")
        item = {
            "input_id": i["id"], "label": i["label"], "help": i["help"],
            "example_filename": i.get("example_filename"), "required": i["required"],
            "formats": i["formats"],
            "accept": ".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "max_size_bytes": max_upload_bytes,
            "multiple": {"max_files": mult["max_files"]} if mult else None,
            "sheet_hint": sheet if isinstance(sheet, str) else None,
            "header_row": i["header_row"],
            "expected_columns": [
                {"header": c.get("header") or c["name"], "required": c["required"], "type": c["type"]}
                for c in i["columns"]
            ],
        }
        if not isinstance(sheet, str):
            item["sheet_index"] = sheet
        inputs.append(item)
    return inputs


def recipe_detail(db: Session, user: CurrentUser, recipe_key: str, version: int | None, settings: Settings) -> dict:
    rec, rv = published_version(db, user, recipe_key, version)
    d = rv.definition
    return {
        "recipe_id": rec.recipe_key, "version": rv.version, "display_name": d["display_name"],
        "description": d.get("description", ""), "sector": sector_dict(rec.sector),
        "functional_validation": d["functional_validation"],
        "published_at": to_local_iso(rv.published_at),
        "inputs": operator_inputs_view(d, settings.max_upload_bytes),
    }
