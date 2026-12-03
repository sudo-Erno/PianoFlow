from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core import Limits, validate_input
from ..models import Upload, utcnow
from ..obs import logger
from ..runtime import Runtime
from ..storage import FileTooLargeError
from .admin_recipes import validate_definition
from .audit import audit
from .catalog import core_recipe, draft_version, published_version
from .errors import ApiError, not_found
from .identity import CurrentUser
from .naming import to_local_iso


def sanitize_filename(name: str | None) -> str:
    """Solo para mostrar. Nunca se usa como ruta."""
    name = unicodedata.normalize("NFC", name or "")
    name = re.split(r"[\\/]", name)[-1]
    name = re.sub(r"[^\w.\- ()]", "_", name).strip(" .")
    if not name:
        return "archivo"
    if len(name) > 255:
        stem, dot, ext = name.rpartition(".")
        name = stem[: 250 - len(ext)] + dot + ext if dot and len(ext) <= 8 else name[:255]
    return name


def storage_ext(clean_name: str) -> str:
    # El motor decide por extensión (checks.py): se conserva la original (si es segura) para que la vea.
    ext = ("." + clean_name.rpartition(".")[2].lower()) if "." in clean_name else ""
    return ext if re.fullmatch(r"\.[a-z0-9]{1,5}", ext) else ".bin"


def serialize(up: Upload, now=None) -> dict:
    now = now or utcnow()
    expired = up.deleted_at is not None or up.expires_at <= now
    return {
        "upload_id": up.id,
        "recipe_id": up.recipe_version.recipe.recipe_key,
        "recipe_version": up.recipe_version.version,
        "input_id": up.input_id,
        "original_filename": up.original_filename,
        "size_bytes": up.size_bytes,
        "sha256": up.sha256,
        "created_at": to_local_iso(up.created_at),
        "expires_at": to_local_iso(up.expires_at),
        "upload_status": "expired" if expired else "active",
        "validation": up.validation_report,
    }


def create_upload(
    db: Session, rt: Runtime, user: CurrentUser, *, recipe_key: str, recipe_version: int | None,
    input_id: str, filename: str | None, read: Callable[[int], bytes], mode: str | None = None,
) -> Upload:
    if not user.can_execute:
        raise ApiError(403, "FORBIDDEN")
    if mode == "test":  # prueba de un draft: solo autores del sector (ADR-0015 §2, ADR-0017)
        if not user.can_author:
            raise ApiError(403, "FORBIDDEN")
        _rec, rv = draft_version(db, user, recipe_key, recipe_version)
        if errs := validate_definition(rv.definition, rt.settings.max_active_uploads_per_user):
            raise ApiError(422, "RECIPE_INVALID", errs)
    else:
        _rec, rv = published_version(db, user, recipe_key, recipe_version)
    recipe = core_recipe(rv)
    if all(i.id != input_id for i in recipe.inputs):
        raise ApiError(422, "VALIDATION_ERROR", [{"field": "input_id", "code": "unknown_input"}])

    s = rt.settings
    active = db.scalar(select(func.count()).select_from(Upload).where(
        Upload.owner_user_id == user.id, Upload.deleted_at.is_(None), Upload.expires_at > utcnow()))
    if active >= s.max_active_uploads_per_user:
        raise ApiError(429, "TOO_MANY_ACTIVE_UPLOADS", headers={"Retry-After": "60"})
    clean = sanitize_filename(filename)
    key = rt.storage.new_upload_key(storage_ext(clean))
    try:
        stored = rt.storage.put_stream(read, s.max_upload_bytes, key)
    except FileTooLargeError:
        raise ApiError(413, "FILE_TOO_LARGE", [{"field": "file", "code": "FILE_TOO_LARGE"}]) from None

    try:
        limits = Limits(max_file_bytes=s.max_upload_bytes, max_rows_per_input=s.max_rows)
        with rt.validation_sem:
            report = validate_input(recipe, input_id, rt.storage.path_for(key), limits=limits)

        now = utcnow()
        purge_now = any(i.code.value in ("FILE_NOT_XLSX", "FILE_HAS_MACROS") for i in report.issues)
        if purge_now:
            rt.storage.delete(key)
        up = Upload(
            owner_user_id=user.id, sector_id=user.sector_id, recipe_version_id=rv.id, input_id=input_id,
            original_filename=clean, storage_key=None if purge_now else key, sha256=stored.sha256,
            size_bytes=stored.size_bytes, validation_status=report.status.value,
            validation_report=report.model_dump(mode="json"), row_count=report.row_count,
            created_at=now, expires_at=now + timedelta(hours=s.upload_ttl_hours),
            deleted_at=now if purge_now else None,
        )
        up.recipe_version = rv
        db.add(up)
        db.flush()
        audit(db, "upload.created", "upload", up.id, actor_user_id=user.id, sector_id=user.sector_id,
              data={"recipe_id": recipe_key, "version": rv.version, "input_id": input_id, "sha256": stored.sha256,
                    "test": mode == "test",
                    "size_bytes": stored.size_bytes, "validation_status": report.status.value})
        db.commit()
    except BaseException:
        # nunca dejar un binario sin fila en DB (validación, flush o commit fallidos)
        db.rollback()
        rt.storage.delete(key)
        raise
    logger.info("upload creado id=%s estado=%s", up.id, report.status.value)
    return up


def get_upload(db: Session, user: CurrentUser, upload_id: str) -> Upload:
    up = db.scalar(select(Upload).where(Upload.id == upload_id, Upload.owner_user_id == user.id))
    if up is None:
        raise not_found("UPLOAD_NOT_FOUND")
    return up
