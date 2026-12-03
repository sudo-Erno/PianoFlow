from __future__ import annotations

import base64
import hashlib
import json
from datetime import datetime
from typing import Any

from sqlalchemy import and_, func, or_, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from ..models import Artifact, Execution, ExecutionInput, RecipeVersion, Upload, utcnow
from ..obs import logger
from ..runtime import Runtime
from .admin_recipes import validate_definition
from .audit import audit
from .catalog import draft_version, published_version
from .errors import ApiError, not_found
from .identity import CurrentUser
from .naming import artifact_filename, to_local_iso

TERMINAL = ("succeeded", "succeeded_with_warnings", "failed", "expired")
ACTIVE = ("queued", "running")
STATUSES = ("queued", "running", *TERMINAL)
VISIBLE_KINDS = ("report", "issues")


def fingerprint(recipe_id: str, version: int, uploads: dict[str, Any], mode: str = "run") -> str:
    payload: dict[str, Any] = {"recipe_id": recipe_id, "recipe_version": version,
                               "uploads": dict(sorted(uploads.items()))}
    if mode != "run":
        payload["mode"] = mode
    canon = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canon.encode()).hexdigest()


def transition(db: Session, execution_id: str, from_status: str, to_status: str, *, actor: str | None = None,
               sector_id: str | None = None, **fields: Any) -> bool:
    """UPDATE condicional (ADR-0010). Devuelve False si el estado esperado ya no es el actual."""
    res = db.execute(update(Execution).where(Execution.id == execution_id, Execution.status == from_status)
                     .values(status=to_status, **fields))
    if res.rowcount != 1:
        return False
    audit(db, "execution.status_changed", "execution", execution_id, actor_user_id=actor, sector_id=sector_id,
          data={"from": from_status, "to": to_status, **({"error_code": fields["error_code"]}
                                                          if fields.get("error_code") else {})})
    return True


def job_failed_issue(reason: str, support_ref: str | None = None) -> dict:
    params: dict[str, Any] = {"reason": reason}
    if support_ref:
        params["support_ref"] = support_ref
    return {"code": "JOB_FAILED", "severity": "blocking", "input_id": None, "step_id": None, "column": None,
            "row_ref": None, "count": 1, "params": params}


def _existing(db: Session, user: CurrentUser, key: str) -> Execution | None:
    return db.scalar(select(Execution).where(Execution.owner_user_id == user.id, Execution.idempotency_key == key))


def create_execution(db: Session, rt: Runtime, queue, user: CurrentUser, *, recipe_key: str, version: int,
                     uploads: dict[str, Any], idempotency_key: str,
                     mode: str = "run") -> tuple[Execution, bool]:
    """Devuelve (ejecución, creada_ahora). `uploads`: {input_id: id | [ids]}. mode=test: draft, solo admin."""
    if not user.can_execute:
        raise ApiError(403, "FORBIDDEN")
    is_test = mode == "test"
    if is_test and not user.can_author:
        raise ApiError(403, "FORBIDDEN")
    fp = fingerprint(recipe_key, version, uploads, mode)

    def replay(ex: Execution) -> tuple[Execution, bool]:
        if ex.request_fingerprint != fp:
            raise ApiError(409, "IDEMPOTENCY_CONFLICT")
        return ex, False

    if (ex := _existing(db, user, idempotency_key)) is not None:
        return replay(ex)

    if is_test:
        rec, rv = draft_version(db, user, recipe_key, version, lock=True)
        if errs := validate_definition(rv.definition, rt.settings.max_active_uploads_per_user):
            raise ApiError(422, "RECIPE_INVALID", errs)
    else:
        rec, rv = published_version(db, user, recipe_key)  # vigente
        if rv.version != version:
            raise ApiError(409, "RECIPE_VERSION_MISMATCH")
    inputs = {i["id"]: i for i in rv.definition["inputs"]}
    unknown = [k for k in uploads if k not in inputs]
    if unknown:
        raise ApiError(422, "VALIDATION_ERROR", [{"field": f"uploads.{k}", "code": "unknown_input"} for k in unknown])
    missing = [k for k, i in inputs.items() if i["required"] and k not in uploads]
    if missing:
        raise ApiError(422, "INPUT_MISSING", [{"field": f"uploads.{k}", "code": "INPUT_MISSING"} for k in missing])

    # Normaliza a listas (orden preservado). Lista solo si la entrada es múltiple y respeta max_files.
    wanted: dict[str, list[tuple[str, str]]] = {}  # input_id -> [(campo, upload_id)]
    bad_multi, too_many, dup = [], [], []
    for input_id, val in uploads.items():
        mult = inputs[input_id].get("multiple")
        if isinstance(val, list):
            if not mult:
                bad_multi.append(f"uploads.{input_id}")
                continue
            ids = [(f"uploads.{input_id}[{n}]", u) for n, u in enumerate(val)]
        else:
            ids = [(f"uploads.{input_id}", val)]
        if len({u for _, u in ids}) != len(ids):
            dup.append(f"uploads.{input_id}")
        if mult and len(ids) > mult["max_files"]:
            too_many.append(f"uploads.{input_id}")
        wanted[input_id] = ids
    if bad_multi:
        raise ApiError(422, "VALIDATION_ERROR", [{"field": f, "code": "multiple_not_allowed"} for f in bad_multi])
    if dup:
        raise ApiError(422, "VALIDATION_ERROR", [{"field": f, "code": "duplicate_upload"} for f in dup])
    if too_many:
        raise ApiError(422, "TOO_MANY_FILES", [{"field": f, "code": "TOO_MANY_FILES",
                                                "max_files": inputs[f.split(".", 1)[1]]["multiple"]["max_files"]}
                                               for f in too_many])

    now = utcnow()
    found: dict[str, list[Upload]] = {}
    not_found_f, mismatch, expired, invalid = [], [], [], []
    for input_id, ids in wanted.items():
        for f, up_id in ids:
            up = db.scalar(select(Upload).where(Upload.id == up_id, Upload.owner_user_id == user.id))
            if up is None:
                not_found_f.append(f)
            elif up.recipe_version_id != rv.id or (is_test and rv.updated_at and up.created_at < rv.updated_at):
                mismatch.append(f)  # en pruebas, editar el borrador invalida las cargas anteriores
            elif up.input_id != input_id:
                not_found_f.append(f)  # no revela nada: el upload no corresponde a esa entrada
            elif up.deleted_at is not None or up.storage_key is None or up.expires_at <= now:
                if up.validation_status == "invalid" and up.storage_key is None:
                    invalid.append(f)
                else:
                    expired.append(f)
            elif up.validation_status == "invalid":
                invalid.append(f)
            else:
                found.setdefault(input_id, []).append(up)
    total = sum(u.size_bytes for ups in found.values() for u in ups)
    if not (not_found_f or mismatch or expired or invalid) and total > rt.settings.max_execution_bytes:
        raise ApiError(413, "FILE_TOO_LARGE", [{"field": "uploads", "code": "EXECUTION_TOO_LARGE",
                                                "limit_bytes": rt.settings.max_execution_bytes,
                                                "total_bytes": total}])
    if not_found_f:
        raise ApiError(404, "UPLOAD_NOT_FOUND", [{"field": f, "code": "UPLOAD_NOT_FOUND"} for f in not_found_f])
    if mismatch:
        raise ApiError(409, "RECIPE_VERSION_MISMATCH", [{"field": f, "code": "RECIPE_VERSION_MISMATCH"} for f in mismatch])
    if expired:
        raise ApiError(410, "UPLOAD_EXPIRED", [{"field": f, "code": "UPLOAD_EXPIRED"} for f in expired])
    if invalid:
        raise ApiError(422, "UPLOAD_INVALID", [{"field": f, "code": "UPLOAD_INVALID"} for f in invalid])

    with rt.user_lock(user.id):  # cupo + alta atómicos por usuario (en PG además, advisory lock de transacción)
        if db.get_bind().dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"exec-quota:{user.id}"})
        active = db.scalar(select(func.count()).select_from(Execution).where(
            Execution.owner_user_id == user.id, Execution.status.in_(ACTIVE)))
        if active >= rt.settings.max_active_executions_per_user:
            raise ApiError(429, "TOO_MANY_ACTIVE_EXECUTIONS", headers={"Retry-After": "10"})

        ex = Execution(recipe_version_id=rv.id, owner_user_id=user.id, sector_id=rec.sector_id, status="queued",
                       idempotency_key=idempotency_key, request_fingerprint=fp, created_at=now,
                       is_test=is_test, definition_sha256=rv.definition_sha256)
        db.add(ex)
        try:
            db.flush()
        except IntegrityError:  # carrera con la misma clave
            db.rollback()
            prev = _existing(db, user, idempotency_key)
            if prev is None:  # no debería ocurrir: la clave única ya no está; reintento seguro para el cliente
                raise ApiError(409, "IDEMPOTENCY_CONFLICT") from None
            return replay(prev)
        for input_id, ups in found.items():
            for pos, up in enumerate(ups, start=1):
                db.add(ExecutionInput(execution_id=ex.id, input_id=input_id, position=pos, upload_id=up.id,
                                      sha256=up.sha256))
        audit(db, "execution.created", "execution", ex.id, actor_user_id=user.id, sector_id=rec.sector_id,
              data={"recipe_id": recipe_key, "version": rv.version, "test": is_test,
                    "inputs": {k: [u.sha256 for u in v] for k, v in found.items()}})
        if is_test:
            audit(db, "recipe.test_executed", "recipe_version", rv.id, actor_user_id=user.id, sector_id=rec.sector_id,
                  data={"recipe_id": recipe_key, "version": rv.version, "execution_id": ex.id,
                        "sha256": rv.definition_sha256})
        db.commit()

    try:
        job_id = queue.enqueue(ex.id)
    except Exception as e:
        logger.error("no se pudo encolar execution=%s tipo=%s", ex.id, type(e).__name__)
        fin = utcnow()
        transition(db, ex.id, "queued", "failed", actor=None, sector_id=ex.sector_id, finished_at=fin,
                   error_code="JOB_FAILED", issues=[job_failed_issue("queue_unavailable")],
                   expires_at=fin + _ttl(rt))
        db.commit()
        raise ApiError(503, "QUEUE_UNAVAILABLE") from e
    if job_id:
        db.execute(update(Execution).where(Execution.id == ex.id).values(job_id=str(job_id)[:64]))
        db.commit()
    return ex, True


def _ttl(rt: Runtime):
    from datetime import timedelta
    return timedelta(days=rt.settings.artifact_ttl_days)


# ------------------------------------------------------------------ lectura

def _visible_query(user: CurrentUser):
    q = select(Execution).options(selectinload(Execution.artifacts), selectinload(Execution.inputs))
    if not user.can_author:  # las pruebas de borradores solo las ven los autores
        q = q.where(Execution.is_test.is_(False))
    if user.sees_sector:
        return q.where(Execution.sector_id == user.sector_id)
    return q.where(Execution.owner_user_id == user.id)


def get_visible(db: Session, rt: Runtime, user: CurrentUser, execution_id: str) -> Execution:
    ex = db.scalar(_visible_query(user).where(Execution.id == execution_id))
    if ex is None:
        raise not_found("EXECUTION_NOT_FOUND")
    from .retention import expire_if_due
    expire_if_due(db, rt, ex)
    return ex


def _period(ex: Execution) -> dict | None:
    if ex.period_from and ex.period_to:
        return {"date_from": ex.period_from.isoformat(), "date_to": ex.period_to.isoformat()}
    return None


def _file_basename(rv: RecipeVersion) -> str:
    return rv.definition["outputs"]["file_basename"]


def _artifact_view(ex: Execution) -> list[dict]:
    if ex.status == "expired":
        return []
    out = []
    for a in sorted(ex.artifacts, key=lambda a: VISIBLE_KINDS.index(a.kind) if a.kind in VISIBLE_KINDS else 99):
        if a.kind not in VISIBLE_KINDS or a.deleted_at is not None:
            continue
        out.append({
            "artifact_id": a.id, "kind": a.kind, "media_type": a.media_type, "size_bytes": a.size_bytes,
            "filename": artifact_filename(_file_basename(ex.recipe_version), a.kind, ex.finished_at or ex.created_at,
                                          ex.period_from, ex.period_to),
        })
    return out


def serialize_execution(db: Session, ex: Execution) -> dict:
    rv = ex.recipe_version
    labels = {i["id"]: i["label"] for i in rv.definition["inputs"]}
    issues = list(ex.issues or [])
    if ex.status == "expired":
        issues.append({"code": "EXECUTION_EXPIRED", "severity": "info", "input_id": None, "step_id": None,
                       "column": None, "row_ref": None, "count": 1, "params": {}})
    inputs = []
    for ei in sorted(ex.inputs, key=lambda i: (list(labels).index(i.input_id) if i.input_id in labels else 99,
                                               i.position)):
        up = ei.upload
        inputs.append({"input_id": ei.input_id, "position": ei.position,
                       "label": labels.get(ei.input_id, ei.input_id), "upload_id": up.id,
                       "original_filename": up.original_filename, "sha256": ei.sha256,
                       "size_bytes": up.size_bytes, "row_count": up.row_count})
    summary = ex.summary
    joins = (ex.metrics or {}).get("joins")
    if summary is not None and joins:
        summary = {**summary, "joins": joins}
    return {
        "execution_id": ex.id,
        "is_test": ex.is_test,
        "recipe": {"recipe_id": rv.recipe.recipe_key, "version": rv.version,
                   "display_name": rv.definition["display_name"],
                   "functional_validation_status": rv.definition["functional_validation"]["status"]},
        "status": ex.status,
        "requested_by": {"user_id": ex.owner.id, "display_name": ex.owner.display_name},
        "sector": {"code": ex.sector.code, "name": ex.sector.name},
        "created_at": to_local_iso(ex.created_at), "started_at": to_local_iso(ex.started_at),
        "finished_at": to_local_iso(ex.finished_at), "expires_at": to_local_iso(ex.expires_at),
        "period": _period(ex), "inputs": inputs, "summary": summary, "issues": issues,
        "artifacts": _artifact_view(ex),
    }


def _encode_cursor(created: datetime, id_: str) -> str:
    return base64.urlsafe_b64encode(f"{created.isoformat()}|{id_}".encode()).decode()


def _decode_cursor(c: str) -> tuple[datetime, str]:
    try:
        raw = base64.urlsafe_b64decode(c.encode()).decode()
        ts, id_ = raw.split("|", 1)
        dt = datetime.fromisoformat(ts)
        if dt.tzinfo is None:
            raise ValueError
        return dt, id_
    except Exception:
        raise ApiError(400, "BAD_REQUEST", [{"field": "cursor", "code": "invalid_cursor"}]) from None


def list_executions(db: Session, rt: Runtime, user: CurrentUser, *, status: str | None, recipe_id: str | None,
                    page_size: int, cursor: str | None, mode: str = "run") -> dict:
    from .retention import expire_if_due
    if status is not None and status not in STATUSES:
        raise ApiError(422, "VALIDATION_ERROR", [{"field": "status", "code": "invalid_status"}])
    if mode not in ("run", "test"):
        raise ApiError(422, "VALIDATION_ERROR", [{"field": "mode", "code": "invalid_mode"}])
    if mode == "test" and not user.can_author:
        raise ApiError(403, "FORBIDDEN")
    q = _visible_query(user).where(Execution.is_test.is_(mode == "test"))
    if status:
        q = q.where(Execution.status == status)
    if recipe_id:
        q = q.join(RecipeVersion, Execution.recipe_version_id == RecipeVersion.id).where(
            RecipeVersion.recipe_id.in_(select_recipe_ids(recipe_id)))
    if cursor:
        c_dt, c_id = _decode_cursor(cursor)
        q = q.where(or_(Execution.created_at < c_dt, and_(Execution.created_at == c_dt, Execution.id < c_id)))
    rows = list(db.scalars(q.order_by(Execution.created_at.desc(), Execution.id.desc()).limit(page_size + 1)))
    page, more = rows[:page_size], len(rows) > page_size
    items = []
    for ex in page:
        expire_if_due(db, rt, ex)
        rv = ex.recipe_version
        can_dl = (ex.owner_user_id == user.id and user.can_execute and ex.status in
                  ("succeeded", "succeeded_with_warnings", "failed") and bool(_artifact_view(ex)))
        items.append({
            "execution_id": ex.id, "recipe_id": rv.recipe.recipe_key, "recipe_version": rv.version,
            "display_name": rv.definition["display_name"], "status": ex.status, "is_test": ex.is_test,
            "requested_by": {"user_id": ex.owner.id, "display_name": ex.owner.display_name},
            "created_at": to_local_iso(ex.created_at), "finished_at": to_local_iso(ex.finished_at),
            "period": _period(ex), "can_download": can_dl,
        })
    return {"items": items, "next_cursor": _encode_cursor(page[-1].created_at, page[-1].id) if more else None}


def select_recipe_ids(recipe_key: str):
    from ..models import Recipe
    return select(Recipe.id).where(Recipe.recipe_key == recipe_key)


def get_artifact(db: Session, rt: Runtime, user: CurrentUser, execution_id: str, artifact_id: str, *, audit_download: bool = True
                 ) -> tuple[Artifact, str, Any]:
    ex = get_visible(db, rt, user, execution_id)
    if not user.can_execute or ex.owner_user_id != user.id:
        # visible pero la acción no está permitida (auditor, o admin sobre ejecución ajena: PENDIENTE de definir)
        raise ApiError(403, "FORBIDDEN")
    art = next((a for a in ex.artifacts if a.id == artifact_id and a.kind in VISIBLE_KINDS), None)
    if art is None:
        raise not_found("ARTIFACT_NOT_FOUND")
    if ex.status == "expired" or art.deleted_at is not None or art.storage_key is None:
        raise ApiError(410, "EXECUTION_EXPIRED")
    path = rt.storage.path_for(art.storage_key)
    if not path.is_file():
        raise ApiError(410, "EXECUTION_EXPIRED")
    name = artifact_filename(_file_basename(ex.recipe_version), art.kind, ex.finished_at or ex.created_at,
                             ex.period_from, ex.period_to)
    if audit_download:
        audit(db, "artifact.downloaded", "artifact", art.id, actor_user_id=user.id, sector_id=ex.sector_id,
              data={"execution_id": ex.id, "kind": art.kind})
        db.commit()
    return art, name, path
