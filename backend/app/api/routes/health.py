from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text

from ...runtime import Runtime
from ..deps import get_queue, get_runtime

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.get("/health/ready")
def ready(rt: Runtime = Depends(get_runtime), queue=Depends(get_queue)):
    ok = True
    try:
        with rt.engine.connect() as c:
            c.execute(text("SELECT 1"))
    except Exception:
        ok = False
    if rt.settings.job_backend == "rq" and not queue.ping():
        ok = False
    if not ok:
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"status": "ok"}
