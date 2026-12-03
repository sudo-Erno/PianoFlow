"""Tarea de ejecución (corre en worker thread/RQ). No importa FastAPI."""

from __future__ import annotations

import hashlib
import traceback
import uuid
from datetime import timedelta

from sqlalchemy import select, update

from ..core import Limits, RunContext, load_recipe, run_recipe
from ..models import Artifact, Execution, ExecutionInput, Upload, utcnow
from ..obs import correlation_id_var, logger
from ..runtime import Runtime, get_default_runtime
from ..services.executions import job_failed_issue, transition
from ..services.seed import canonical_sha256


def file_sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


EXT = {"report": ".xlsx", "issues": ".xlsx", "manifest": ".json"}


def run_execution_job(execution_id: str) -> None:
    """Punto de entrada RQ: solo recibe el id; todo lo demás sale de DB y variables de entorno."""
    run_execution(execution_id, get_default_runtime())


def _fail(rt: Runtime, execution_id: str, reason: str, support_ref: str, from_status: str = "running") -> None:
    now = utcnow()
    with rt.session_factory() as db:
        ex = db.get(Execution, execution_id)
        transition(db, execution_id, from_status, "failed", sector_id=ex.sector_id if ex else None, finished_at=now,
                   error_code="JOB_FAILED", issues=[job_failed_issue(reason, support_ref)],
                   expires_at=now + timedelta(days=rt.settings.artifact_ttl_days))
        db.commit()


def run_execution(execution_id: str, rt: Runtime | None = None) -> None:
    rt = rt or get_default_runtime()
    support_ref = str(uuid.uuid4())
    correlation_id_var.set(support_ref)
    with rt.session_factory() as db:
        ex = db.get(Execution, execution_id)
        if ex is None:
            return
        started = utcnow()
        # idempotencia del worker: solo uno pasa de queued a running
        if not transition(db, execution_id, "queued", "running", sector_id=ex.sector_id, started_at=started):
            db.rollback()
            return
        db.execute(update(Execution).where(Execution.id == execution_id).values(attempt=Execution.attempt + 1))
        db.commit()

    tmp = None
    stored_keys: list[str] = []
    try:
        tmp = rt.storage.tmp_dir(execution_id)
        with rt.session_factory() as db:
            ex = db.get(Execution, execution_id)
            definition = ex.recipe_version.definition
            if ex.definition_sha256 and canonical_sha256(definition) != ex.definition_sha256:
                # el borrador se editó entre el alta y la corrida: la prueba no valdría para el hash registrado
                _fail(rt, execution_id, "definition_changed", support_ref)
                return
            recipe = load_recipe(definition)
            multi = {i["id"] for i in definition["inputs"] if i.get("multiple")}
            rows = db.execute(
                select(ExecutionInput, Upload).join(Upload, Upload.id == ExecutionInput.upload_id)
                .where(ExecutionInput.execution_id == execution_id)
                .order_by(ExecutionInput.input_id, ExecutionInput.position)).all()
            paths: dict = {}
            expected, periods = {}, {}
            for ei, up in rows:
                if up.storage_key is None or not rt.storage.exists(up.storage_key):
                    _fail(rt, execution_id, "input_missing", support_ref)
                    return
                p = rt.storage.path_for(up.storage_key)
                if ei.input_id in multi:
                    paths.setdefault(ei.input_id, []).append(p)
                    if file_sha256(p) != ei.sha256:  # el motor informa un hash por entrada: se verifica por archivo
                        _fail(rt, execution_id, "input_hash_mismatch", support_ref)
                        return
                else:
                    paths[ei.input_id] = p
                    expected[ei.input_id] = ei.sha256
                rep = (up.validation_report or {}).get("period")
                if rep:
                    periods.setdefault(ei.input_id, []).append(rep)
            sector_id = ex.sector_id

        s = rt.settings
        result = run_recipe(recipe, paths, tmp, limits=Limits(max_file_bytes=s.max_upload_bytes,
                                                              max_rows_per_input=s.max_rows),
                            context=RunContext(executed_at=utcnow(), execution_id=execution_id))
        if any(result.input_hashes.get(k) != v for k, v in expected.items()):
            _fail(rt, execution_id, "input_hash_mismatch", support_ref)
            return

        now = utcnow()
        expires = now + timedelta(days=s.artifact_ttl_days)
        reps = periods.get(recipe.summary.processed_input)
        period = ({"date_from": min(r["date_from"] for r in reps), "date_to": max(r["date_to"] for r in reps)}
                  if reps else None)
        with rt.session_factory() as db:
            for af in result.artifacts:
                key = f"artifacts/{execution_id}/{af.kind.value}{EXT[af.kind.value]}"
                stored = rt.storage.adopt(af.path, key)
                stored_keys.append(key)
                db.add(Artifact(execution_id=execution_id, kind=af.kind.value, storage_key=key,
                                sha256=stored.sha256, size_bytes=stored.size_bytes, media_type=af.media_type,
                                created_at=now, expires_at=expires))
            values = dict(
                finished_at=now, expires_at=expires, summary=None, metrics=None,
                issues=[i.model_dump(mode="json") for i in result.issues],
            )
            if result.metrics is not None:
                values["summary"] = result.metrics.headline.model_dump(mode="json")
                values["metrics"] = result.metrics.model_dump(mode="json")
            if period:
                from datetime import date
                values["period_from"] = date.fromisoformat(period["date_from"])
                values["period_to"] = date.fromisoformat(period["date_to"])
            if result.status.value == "failed":
                values["error_code"] = "RUN_FAILED"
            ok = transition(db, execution_id, "running", result.status.value, sector_id=sector_id, **values)
            if not ok:  # otro proceso (p. ej. purge por timeout) ya la cerró
                db.rollback()
                for k in stored_keys:
                    rt.storage.delete(k)
                return
            db.commit()
        logger.info("ejecución terminada id=%s estado=%s", execution_id, result.status.value)
    except Exception as e:
        # Sin mensaje de la excepción (podría contener datos): tipo + frames para soporte.
        frames = "; ".join(f"{f.name}:{f.lineno}" for f in traceback.extract_tb(e.__traceback__)[-4:])
        logger.error("ejecución falló id=%s ref=%s tipo=%s en=%s", execution_id, support_ref, type(e).__name__, frames)
        for k in stored_keys:
            rt.storage.delete(k)
        try:
            with rt.session_factory() as db:
                db.query(Artifact).filter(Artifact.execution_id == execution_id).delete()
                db.commit()
            _fail(rt, execution_id, "unexpected", support_ref)
        except Exception:
            logger.error("no se pudo registrar el fallo id=%s ref=%s", execution_id, support_ref)
    finally:
        if tmp is not None:
            rt.storage.delete_prefix_dir(f"tmp/{execution_id}")
