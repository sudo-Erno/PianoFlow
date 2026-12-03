"""Seed de sectores/usuarios ficticios (solo dev_auth) y recetas de recipes/examples (ADR-0008)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..core import RecipeDefinitionError, load_recipe
from ..models import Recipe, RecipeVersion, Sector, User, utcnow
from ..settings import Settings
from .audit import audit

DEV_SECTORS = {"demo_comercial": "Comercial (demo)", "demo_seguros": "Seguros (demo)"}
DEV_USERS = [
    ("op_demo", "Operadora Demo", "operator", "demo_comercial"),
    ("op_otro_sector", "Operador Otro Sector", "operator", "demo_seguros"),
    ("admin_demo", "Administrador Demo", "admin", "demo_comercial"),
    ("auditor_demo", "Auditor Demo", "auditor", "demo_comercial"),
    ("admin_otro_sector", "Administrador Otro Sector", "admin", "demo_seguros"),
]


class SeedError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


def canonical_sha256(definition: dict) -> str:
    canon = json.dumps(definition, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def _get_sector(db: Session, code: str, settings: Settings) -> Sector:
    s = db.scalar(select(Sector).where(Sector.code == code))
    if s:
        return s
    if settings.env in ("development", "test") and code.startswith("demo_"):
        s = Sector(code=code, name=DEV_SECTORS.get(code, code))
        db.add(s)
        db.flush()
        return s
    raise SeedError("SECTOR_NOT_FOUND", f"El sector '{code}' no existe")


def seed_dev_users(db: Session, settings: Settings) -> None:
    if not settings.dev_seed_enabled:
        return
    for code in DEV_SECTORS:
        _get_sector(db, code, settings)
    for username, name, role, sector_code in DEV_USERS:
        if db.scalar(select(User).where(User.username == username)) is None:
            sector = _get_sector(db, sector_code, settings)
            db.add(User(username=username, display_name=name, role=role, sector_id=sector.id))
    db.flush()


def seed_recipes(db: Session, recipes_dir: Path, settings: Settings) -> None:
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(727001)"))
    for path in sorted(Path(recipes_dir).glob("*.json")):
        definition = json.loads(path.read_text(encoding="utf-8"))
        try:
            recipe = load_recipe(definition)
        except RecipeDefinitionError as e:
            raise SeedError("RECIPE_INVALID", f"{path.name}: {e.errors[0].path} {e.errors[0].code}") from e
        sha = canonical_sha256(definition)
        sector = _get_sector(db, recipe.sector, settings)
        rec = db.scalar(select(Recipe).where(Recipe.recipe_key == recipe.recipe_id))
        if rec is None:
            rec = Recipe(recipe_key=recipe.recipe_id, sector_id=sector.id, display_name=recipe.display_name)
            db.add(rec)
            db.flush()
        existing = db.scalar(
            select(RecipeVersion).where(RecipeVersion.recipe_id == rec.id, RecipeVersion.version == recipe.version)
        )
        if existing is not None:
            if existing.definition_sha256 != sha:
                raise SeedError(
                    "RECIPE_VERSION_IMMUTABLE",
                    f"{path.name}: la versión {recipe.version} de {recipe.recipe_id} ya está publicada con otro "
                    "contenido; incrementá 'version'",
                )
            continue
        current = db.scalar(
            select(RecipeVersion).where(RecipeVersion.recipe_id == rec.id, RecipeVersion.status == "published")
        )
        status = "published"
        if current is not None:
            if current.version > recipe.version:
                status = "retired"
            else:
                current.status = "retired"
                db.flush()
        rec.display_name = recipe.display_name
        now = utcnow()
        rv = RecipeVersion(
            recipe_id=rec.id, version=recipe.version, schema_version=recipe.schema_version,
            definition=definition, definition_sha256=sha, status=status, source="seed", published_at=now,
        )
        db.add(rv)
        db.flush()
        audit(db, "recipe_version.seeded", "recipe_version", rv.id, sector_id=sector.id,
              data={"recipe_id": recipe.recipe_id, "version": recipe.version, "sha256": sha, "status": status})
    db.flush()
