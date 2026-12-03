"""Ciclo de vida editable de recetas (ADR-0015 §2). Solo rol admin; el sector lo fija el servidor.

Un draft puede guardarse incompleto (el asistente lo necesita); solo se exige que sea un objeto con `recipe_id`
válido. Probar y publicar exigen definición válida.
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core import RecipeDefinitionError, load_recipe
from ..models import (
    Artifact,
    AuditEvent,
    Execution,
    Recipe,
    RecipeVersion,
    Upload,
    User,
    utcnow,
)
from ..runtime import Runtime
from .audit import audit
from .catalog import operator_inputs_view
from .errors import ApiError, not_found
from .identity import PERMISSIONS, CurrentUser
from .naming import to_local_iso
from .seed import canonical_sha256

RECIPE_ID_RE = re.compile(r"^[a-z][a-z0-9_]{2,63}$")
MAX_DEFINITION_BYTES = 512 * 1024
MAX_ERRORS = 100
OK_TEST = ("succeeded", "succeeded_with_warnings")


AUTHOR_ROLES = tuple(r for r, perms in PERMISSIONS.items() if "recipes:admin" in perms)


def require_admin(user: CurrentUser) -> None:
    if not user.can_author:
        raise ApiError(403, "FORBIDDEN")


def _msg(e: Any) -> str:
    return getattr(e, "message_es", None) or e.message


def _dotted(path: str) -> str:
    """`steps[2].on[0]` -> `steps.2.on.0` (ADR-0015 §5.2)."""
    return re.sub(r"\[(\d+)\]", r".\1", path)


def _error_dicts(exc: RecipeDefinitionError) -> list[dict]:
    return [{"path": _dotted(e.path), "code": e.code, "message_es": _msg(e)} for e in exc.errors[:MAX_ERRORS]]


def _normalize(definition: Any, user: CurrentUser, version: int, recipe_key: str | None = None) -> dict:
    """Copia con `version` y `sector` fijados por el servidor (se ignora lo que mande el cliente)."""
    if not isinstance(definition, dict):
        raise ApiError(422, "RECIPE_INVALID", [{"path": "", "code": "invalid_value",
                                                 "message_es": "La definición debe ser un objeto."}])
    if len(json.dumps(definition, default=str)) > MAX_DEFINITION_BYTES:
        raise ApiError(422, "RECIPE_INVALID", [{"path": "", "code": "limit_exceeded",
                                                 "message_es": "La definición es demasiado grande."}])
    d = copy.deepcopy(definition)
    d["version"] = version
    d["sector"] = user.sector_code
    if recipe_key is not None:
        if d.get("recipe_id", recipe_key) != recipe_key:
            raise ApiError(422, "RECIPE_INVALID", [{"path": "recipe_id", "code": "immutable",
                                                     "message_es": "El identificador del proceso no se puede cambiar."}])
        d["recipe_id"] = recipe_key
    rid = d.get("recipe_id")
    if not isinstance(rid, str) or not RECIPE_ID_RE.match(rid):
        raise ApiError(422, "RECIPE_INVALID", [{"path": "recipe_id", "code": "invalid_value",
                                                 "message_es": "El identificador debe tener 3 a 64 caracteres: "
                                                               "minúsculas, números y guion bajo, empezando con letra."}])
    return d


def _quota_errors(definition: dict, cap: int) -> list[dict]:
    """Una entrada múltiple no puede pedir más archivos que cargas activas permitidas por usuario."""
    out = []
    inputs = definition.get("inputs")
    for i, inp in enumerate(inputs if isinstance(inputs, list) else []):
        mult = inp.get("multiple") if isinstance(inp, dict) else None
        mf = mult.get("max_files") if isinstance(mult, dict) else None
        if isinstance(mf, int) and mf > cap:
            label = inp.get("label") if isinstance(inp.get("label"), str) else inp.get("id")
            out.append({"path": f"inputs.{i}.multiple.max_files", "code": "limit_exceeded",
                        "message_es": f"La fuente «{label}» admite hasta {mf} archivos, pero cada persona puede tener "
                                      f"como máximo {cap} archivos cargados a la vez. Bajá el máximo a {cap} o menos."})
    return out


def validate_definition(definition: dict, cap: int | None = None) -> list[dict]:
    try:
        load_recipe(definition)
    except RecipeDefinitionError as e:
        return _error_dicts(e)
    except Exception:  # definición mal formada que el motor no esperaba: nunca exponer la excepción
        return [{"path": "", "code": "invalid_value", "message_es": "No se pudo interpretar la definición."}]
    return _quota_errors(definition, cap) if cap is not None else []


def validate_only(user: CurrentUser, definition: Any, cap: int | None = None) -> dict:
    require_admin(user)
    if not isinstance(definition, dict):
        return {"valid": False, "errors": [{"path": "", "code": "invalid_value",
                                            "message_es": "La definición debe ser un objeto."}]}
    d = copy.deepcopy(definition)
    d["version"], d["sector"] = 1, user.sector_code
    errors = validate_definition(d, cap)
    return {"valid": not errors, "errors": errors}


def _recipe(db: Session, user: CurrentUser, key: str) -> Recipe:
    rec = db.scalar(select(Recipe).where(Recipe.recipe_key == key, Recipe.sector_id == user.sector_id))
    if rec is None:
        raise not_found("RECIPE_NOT_FOUND")
    return rec


def _version(db: Session, user: CurrentUser, key: str, version: int, *, lock: bool = False,
             show_discarded: bool = False) -> tuple[Recipe, RecipeVersion]:
    """`lock`: SELECT ... FOR UPDATE (PostgreSQL) y relectura de la fila: serializa PUT, publicar y descartar."""
    rec = _recipe(db, user, key)
    q = select(RecipeVersion).where(RecipeVersion.recipe_id == rec.id, RecipeVersion.version == version)
    if lock:
        q = q.with_for_update().execution_options(populate_existing=True)
    rv = db.scalar(q)
    if rv is None or (rv.status == "discarded" and not show_discarded):  # descartadas: ocultas
        raise not_found("RECIPE_NOT_FOUND")
    return rec, rv


def _user_ref(db: Session, user_id: str | None) -> dict | None:
    if not user_id:
        return None
    u = db.get(User, user_id)
    return None if u is None else {"user_id": u.id, "display_name": u.display_name}


def good_test(db: Session, rv: RecipeVersion, user: CurrentUser) -> Execution | None:
    """Última prueba exitosa del MISMO hash actual, lanzada por un autor del sector."""
    return db.scalar(
        select(Execution).join(User, User.id == Execution.owner_user_id)
        .where(Execution.recipe_version_id == rv.id, Execution.is_test.is_(True),
               Execution.definition_sha256 == rv.definition_sha256, Execution.status.in_(OK_TEST),
               User.role.in_(AUTHOR_ROLES), User.sector_id == user.sector_id)
        .order_by(Execution.created_at.desc()).limit(1))


def _last_test(db: Session, rv: RecipeVersion) -> Execution | None:
    return db.scalar(select(Execution).where(Execution.recipe_version_id == rv.id, Execution.is_test.is_(True))
                     .order_by(Execution.created_at.desc()).limit(1))


def _summary(db: Session, rec: Recipe, rv: RecipeVersion) -> dict:
    d = rv.definition if isinstance(rv.definition, dict) else {}
    return {
        "version": rv.version, "status": rv.status, "source": rv.source,
        "display_name": d.get("display_name") if isinstance(d.get("display_name"), str) else rec.display_name,
        "definition_sha256": rv.definition_sha256,
        "created_by": _user_ref(db, rv.created_by), "created_at": to_local_iso(rv.created_at),
        "updated_at": to_local_iso(rv.updated_at), "published_at": to_local_iso(rv.published_at),
        "published_by": _user_ref(db, rv.published_by),
    }


def list_recipes(db: Session, user: CurrentUser) -> dict:
    require_admin(user)
    recs = db.scalars(select(Recipe).where(Recipe.sector_id == user.sector_id).order_by(Recipe.display_name)).all()
    items = []
    for rec in recs:
        versions = db.scalars(select(RecipeVersion).where(RecipeVersion.recipe_id == rec.id,
                                                           RecipeVersion.status != "discarded")
                              .order_by(RecipeVersion.version.desc())).all()
        if not versions:
            continue  # receta cuyo único borrador se descartó: oculta, pero su recipe_id sigue ocupado
        items.append({"recipe_id": rec.recipe_key, "display_name": rec.display_name,
                      "sector": {"code": user.sector_code, "name": user.sector_name},
                      "versions": [_summary(db, rec, v) for v in versions]})
    return {"items": items}


def version_view(db: Session, rt: Runtime, user: CurrentUser, rec: Recipe, rv: RecipeVersion) -> dict:
    errors = validate_definition(rv.definition, rt.settings.max_active_uploads_per_user)
    lt = _last_test(db, rv)
    ok = good_test(db, rv, user) if rv.status == "draft" else None
    out = _summary(db, rec, rv)
    out.update({
        "recipe_id": rec.recipe_key, "definition": rv.definition,
        "validation": {"valid": not errors, "errors": errors},
        "last_test": None if lt is None else {
            "execution_id": lt.id, "status": lt.status, "finished_at": to_local_iso(lt.finished_at),
            "matches_current_definition": lt.definition_sha256 == rv.definition_sha256},
        "can_publish": rv.status == "draft" and not errors and ok is not None,
        "inputs": None if errors else operator_inputs_view(rv.definition, rt.settings.max_upload_bytes),
    })
    return out


def get_version(db: Session, rt: Runtime, user: CurrentUser, key: str, version: int) -> dict:
    require_admin(user)
    rec, rv = _version(db, user, key, version)
    return version_view(db, rt, user, rec, rv)


def create_recipe(db: Session, rt: Runtime, user: CurrentUser, definition: Any) -> dict:
    require_admin(user)
    d = _normalize(definition, user, 1)
    key = d["recipe_id"]
    if db.scalar(select(Recipe.id).where(Recipe.recipe_key == key)) is not None:
        raise ApiError(409, "RECIPE_ID_TAKEN")
    sha = canonical_sha256(d)
    name = d.get("display_name") if isinstance(d.get("display_name"), str) and d["display_name"].strip() else key
    now = utcnow()
    try:
        rec = Recipe(recipe_key=key, sector_id=user.sector_id, display_name=name[:80])
        db.add(rec)
        db.flush()
        rv = RecipeVersion(recipe_id=rec.id, version=1, schema_version=str(d.get("schema_version", "1.0"))[:8],
                           definition=d, definition_sha256=sha, status="draft", source="admin",
                           created_by=user.id, created_at=now, updated_at=now)
        db.add(rv)
        db.flush()
        audit(db, "recipe.created", "recipe_version", rv.id, actor_user_id=user.id, sector_id=user.sector_id,
              data={"recipe_id": key, "version": 1, "sha256": sha})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(409, "RECIPE_ID_TAKEN") from None
    return version_view(db, rt, user, rec, rv)


def _etag(value: str | None) -> str | None:
    if not value:
        return None
    v = value.strip()
    if v.startswith("W/"):
        v = v[2:]
    return v.strip('"') or None


def _conflict_details(db: Session, rv: RecipeVersion) -> dict:
    last = db.scalar(select(AuditEvent).where(
        AuditEvent.entity_type == "recipe_version", AuditEvent.entity_id == rv.id,
        AuditEvent.event_type.in_(("recipe.draft_updated", "recipe.created"))).order_by(AuditEvent.id.desc()).limit(1))
    ref = _user_ref(db, last.actor_user_id if last else rv.created_by)
    return {"current_definition_sha256": rv.definition_sha256,
            "updated_by_display": ref["display_name"] if ref else None,
            "updated_at": to_local_iso(rv.updated_at)}


def update_draft(db: Session, rt: Runtime, user: CurrentUser, key: str, version: int, definition: Any,
                 if_match: str | None) -> dict:
    require_admin(user)
    rec, rv = _version(db, user, key, version, lock=True)
    if rv.status != "draft":
        raise ApiError(409, "RECIPE_VERSION_IMMUTABLE")
    expected = _etag(if_match)
    if expected is None:
        raise ApiError(422, "VALIDATION_ERROR", [{"field": "If-Match", "code": "missing"}])
    d = _normalize(definition, user, rv.version, key)
    sha, old = canonical_sha256(d), rv.definition_sha256
    # UPDATE condicional: la comparación con el hash esperado y la escritura son atómicas
    name = d.get("display_name") if isinstance(d.get("display_name"), str) and d["display_name"].strip() else key
    res = db.execute(update(RecipeVersion).where(
        RecipeVersion.id == rv.id, RecipeVersion.status == "draft", RecipeVersion.definition_sha256 == expected)
        .values(definition=d, definition_sha256=sha, updated_at=utcnow(),
                schema_version=str(d.get("schema_version", "1.0"))[:8]))
    if res.rowcount != 1:
        db.rollback()
        db.refresh(rv)
        raise ApiError(409, "EDIT_CONFLICT", [_conflict_details(db, rv)])
    db.execute(update(Recipe).where(Recipe.id == rec.id).values(display_name=name[:80]))
    audit(db, "recipe.draft_updated", "recipe_version", rv.id, actor_user_id=user.id, sector_id=user.sector_id,
          data={"recipe_id": key, "version": version, "sha256_before": old, "sha256_after": sha})
    db.commit()
    db.refresh(rv)
    db.refresh(rec)
    return version_view(db, rt, user, rec, rv)


def new_draft(db: Session, rt: Runtime, user: CurrentUser, key: str, from_version: int | None) -> dict:
    require_admin(user)
    rec = _recipe(db, user, key)
    versions = db.scalars(select(RecipeVersion).where(RecipeVersion.recipe_id == rec.id)
                          .order_by(RecipeVersion.version)).all()
    visible = [v for v in versions if v.status != "discarded"]
    if any(v.status == "draft" for v in visible):
        raise ApiError(409, "DRAFT_EXISTS")
    if from_version is not None:
        src = next((v for v in visible if v.version == from_version), None)
    else:
        src = next((v for v in visible if v.status == "published"), None) or (visible[-1] if visible else None)
    if src is None:
        raise not_found("RECIPE_NOT_FOUND")
    nxt = max(v.version for v in versions) + 1  # incluye descartadas: el número no se reutiliza
    d = _normalize(src.definition, user, nxt, key)
    sha = canonical_sha256(d)
    now = utcnow()
    rv = RecipeVersion(recipe_id=rec.id, version=nxt, schema_version=src.schema_version, definition=d,
                       definition_sha256=sha, status="draft", source="admin", created_by=user.id,
                       created_at=now, updated_at=now)
    db.add(rv)
    try:
        db.flush()
    except IntegrityError:  # carrera: otro admin creó la versión/draft a la vez
        db.rollback()
        raise ApiError(409, "DRAFT_EXISTS") from None
    audit(db, "recipe.created", "recipe_version", rv.id, actor_user_id=user.id, sector_id=user.sector_id,
          data={"recipe_id": key, "version": nxt, "sha256": sha, "copied_from": src.version})
    db.commit()
    return version_view(db, rt, user, rec, rv)


def discard_draft(db: Session, rt: Runtime, user: CurrentUser, key: str, version: int) -> None:
    """Borrado lógico (ADR-0015 §5.7): la versión pasa a `discarded`; se borran los binarios de sus pruebas, pero
    las filas de versión, ejecución y carga quedan para que la auditoría no apunte a ids inexistentes."""
    from .executions import transition  # import tardío: executions importa este módulo

    require_admin(user)
    _rec, rv = _version(db, user, key, version, lock=True, show_discarded=True)
    if rv.status == "discarded":
        return  # idempotente
    if rv.status != "draft":
        raise ApiError(409, "RECIPE_VERSION_IMMUTABLE")
    active = db.scalar(select(func.count()).select_from(Execution).where(
        Execution.recipe_version_id == rv.id, Execution.status.in_(("queued", "running"))))
    if active:
        raise ApiError(409, "TEST_IN_PROGRESS")
    now = utcnow()
    keys: list[str] = []
    for up in db.scalars(select(Upload).where(Upload.recipe_version_id == rv.id)):
        if up.storage_key:
            keys.append(up.storage_key)
        up.storage_key, up.deleted_at = None, up.deleted_at or now
    exs = db.scalars(select(Execution).where(Execution.recipe_version_id == rv.id)).all()
    for ex in exs:
        for a in db.scalars(select(Artifact).where(Artifact.execution_id == ex.id)):
            if a.storage_key:
                keys.append(a.storage_key)
            a.storage_key, a.deleted_at = None, a.deleted_at or now
        if ex.status != "expired":
            transition(db, ex.id, ex.status, "expired", actor=user.id, sector_id=ex.sector_id)
    rv.status = "discarded"
    audit(db, "recipe.draft_discarded", "recipe_version", rv.id, actor_user_id=user.id, sector_id=user.sector_id,
          data={"recipe_id": key, "version": version, "sha256": rv.definition_sha256, "tests_discarded": len(exs)})
    db.commit()
    for k in keys:
        rt.storage.delete(k)


def _requirements(db: Session, rt: Runtime, user: CurrentUser, rv: RecipeVersion
                  ) -> tuple[list[dict], Execution | None]:
    unmet = []
    errors = validate_definition(rv.definition, rt.settings.max_active_uploads_per_user)
    if errors:
        unmet.append({"field": "definition", "code": "DEFINITION_INVALID"})
    test = good_test(db, rv, user)
    if test is None:
        unmet.append({"field": "test_execution", "code": "TEST_REQUIRED"})
    return unmet, test


def publish(db: Session, rt: Runtime, user: CurrentUser, key: str, version: int) -> dict:
    require_admin(user)
    rec, rv = _version(db, user, key, version, lock=True)
    if rv.status == "published":
        return version_view(db, rt, user, rec, rv)  # idempotente
    if rv.status != "draft":
        raise ApiError(409, "RECIPE_VERSION_IMMUTABLE")
    unmet, test = _requirements(db, rt, user, rv)
    if unmet or test is None:
        raise ApiError(409, "PUBLISH_REQUIREMENTS_NOT_MET", unmet)
    prev = db.scalar(select(RecipeVersion).where(RecipeVersion.recipe_id == rec.id,
                                                 RecipeVersion.status == "published"))
    try:
        if prev is not None:
            prev.status = "retired"
            db.flush()
        # Publicación condicional: solo si sigue siendo draft con el MISMO hash que se probó (cierra la carrera
        # PUT <-> publicar aun sin bloqueo de filas, p. ej. SQLite).
        res = db.execute(update(RecipeVersion).where(
            RecipeVersion.id == rv.id, RecipeVersion.status == "draft",
            RecipeVersion.definition_sha256 == test.definition_sha256)
            .values(status="published", published_at=utcnow(), published_by=user.id))
        if res.rowcount != 1:
            db.rollback()
            raise ApiError(409, "PUBLISH_REQUIREMENTS_NOT_MET", [{"field": "definition", "code": "DEFINITION_CHANGED"}])
        audit(db, "recipe.published", "recipe_version", rv.id, actor_user_id=user.id, sector_id=user.sector_id,
              data={"recipe_id": key, "version": version, "sha256": test.definition_sha256,
                    "test_execution_id": test.id, "retired_version": prev.version if prev else None})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(409, "PUBLISH_REQUIREMENTS_NOT_MET", [{"field": "version", "code": "CONCURRENT_PUBLISH"}]) \
            from None
    db.refresh(rv)
    return version_view(db, rt, user, rec, rv)


def retire(db: Session, rt: Runtime, user: CurrentUser, key: str, version: int) -> dict:
    require_admin(user)
    rec, rv = _version(db, user, key, version)
    if rv.status == "retired":
        return version_view(db, rt, user, rec, rv)  # idempotente
    if rv.status != "published":
        raise ApiError(409, "RECIPE_VERSION_MISMATCH")
    rv.status = "retired"
    audit(db, "recipe.retired", "recipe_version", rv.id, actor_user_id=user.id, sector_id=user.sector_id,
          data={"recipe_id": key, "version": version, "sha256": rv.definition_sha256})
    db.commit()
    return version_view(db, rt, user, rec, rv)
