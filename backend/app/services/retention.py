"""Retención (ADR-0006): borra binarios vencidos, marca ejecuciones expiradas y recupera ejecuciones colgadas."""

from __future__ import annotations

import contextlib
import shutil
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Artifact, Execution, Upload, utcnow
from ..obs import logger
from ..runtime import Runtime
from .audit import audit
from .executions import job_failed_issue, transition


def expire_if_due(db: Session, rt: Runtime, ex: Execution, now: datetime | None = None) -> bool:
    now = now or utcnow()
    if ex.status not in ("succeeded", "succeeded_with_warnings", "failed") or ex.expires_at is None \
            or ex.expires_at > now:
        return False
    for a in ex.artifacts:
        if a.storage_key:
            rt.storage.delete(a.storage_key)
        a.storage_key, a.deleted_at = None, now
    prev = ex.status
    if transition(db, ex.id, prev, "expired", sector_id=ex.sector_id):
        audit(db, "execution.expired", "execution", ex.id, sector_id=ex.sector_id, data={})
    db.commit()
    db.refresh(ex)
    return True


def _sweep_orphans(rt: Runtime, db: Session, now: datetime) -> dict[str, int]:
    """Binarios sin fila en DB (cargas abortadas, `.part`) y tmp/ de ejecuciones muertas, con período de gracia."""
    grace = max(3600, rt.settings.job_timeout_s + 60)
    cutoff = now.timestamp() - grace
    known = {k for (k,) in db.execute(select(Upload.storage_key).where(Upload.storage_key.is_not(None)))}
    known |= {k for (k,) in db.execute(select(Artifact.storage_key).where(Artifact.storage_key.is_not(None)))}
    orphans = tmp_dirs = 0
    base = rt.storage.base
    for sub in ("uploads", "artifacts"):
        for f in (base / sub).rglob("*"):
            try:
                if f.is_file() and f.relative_to(base).as_posix() not in known and f.stat().st_mtime < cutoff:
                    f.unlink()
                    orphans += 1
            except OSError:
                continue
        for d in sorted((p for p in (base / sub).rglob("*") if p.is_dir()), reverse=True):
            with contextlib.suppress(OSError):
                d.rmdir()  # solo si quedó vacío
    for d in (base / "tmp").iterdir():
        try:
            if d.stat().st_mtime < cutoff:
                shutil.rmtree(d, ignore_errors=True)
                tmp_dirs += 1
        except OSError:
            continue
    return {"orphan_files": orphans, "tmp_dirs": tmp_dirs}


def purge_expired(rt: Runtime, now: datetime | None = None) -> dict[str, int]:
    counts = {"uploads": 0, "executions": 0, "stale_running": 0}
    now = now or utcnow()
    with rt.session_factory() as db:
        for up in db.scalars(select(Upload).where(Upload.deleted_at.is_(None), Upload.expires_at <= now)):
            if up.storage_key:
                rt.storage.delete(up.storage_key)
            up.storage_key, up.deleted_at = None, now
            audit(db, "upload.purged", "upload", up.id, sector_id=up.sector_id, data={})
            counts["uploads"] += 1
        db.commit()
        due = db.scalars(select(Execution).where(
            Execution.status.in_(("succeeded", "succeeded_with_warnings", "failed")), Execution.expires_at <= now))
        for ex in list(due):
            if expire_if_due(db, rt, ex, now):
                counts["executions"] += 1
        # `running` sin terminar pasado timeout + margen: el worker murió; se libera el cupo del usuario
        limit = timedelta(seconds=rt.settings.job_timeout_s + 60)
        for ex in db.scalars(select(Execution).where(Execution.status == "running")):
            if ex.started_at and ex.started_at + limit < now and transition(
                    db, ex.id, "running", "failed", sector_id=ex.sector_id, finished_at=now,
                    error_code="JOB_FAILED", issues=[job_failed_issue("worker_lost")],
                    expires_at=now + timedelta(days=rt.settings.artifact_ttl_days)):
                counts["stale_running"] += 1
        db.commit()
        counts.update(_sweep_orphans(rt, db, now))
    logger.info("purge: %s", counts)
    return counts
