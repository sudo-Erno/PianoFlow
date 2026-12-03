"""Aplicación FastAPI de PianoFlow (POC, datos sintéticos)."""

from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .api import api_router
from .api.errors import install_error_handlers
from .api.middleware import CorrelationAndLimitMiddleware
from .db import upgrade_head
from .obs import install_log_filters
from .runtime import Runtime, build_runtime, set_default_runtime
from .services.seed import seed_dev_users, seed_recipes
from .settings import Settings, get_settings
from .workers.purge import run_loop
from .workers.queue import make_queue


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.getLogger("pianoflow").setLevel(logging.INFO)
    install_log_filters()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        rt: Runtime = build_runtime(settings)
        set_default_runtime(rt)
        if settings.migrate_on_start:
            upgrade_head(settings.database_url)
        with rt.session_factory() as db:
            seed_dev_users(db, settings)
            seed_recipes(db, settings.recipes_dir, settings)
            db.commit()
        app.state.runtime = rt
        app.state.queue = make_queue(rt)
        stop = threading.Event()
        purger = None
        if settings.job_backend == "thread":
            purger = threading.Thread(target=run_loop, args=(rt, settings.purge_interval_s, stop),
                                      name="pf-purge", daemon=True)
            purger.start()  # primera pasada inmediata y luego cada purge_interval_s
        try:
            yield
        finally:
            stop.set()
            if purger:
                purger.join(timeout=30)
            app.state.queue.close()
            set_default_runtime(None)
            rt.dispose()

    app = FastAPI(title="PianoFlow API", version="0.1.0", lifespan=lifespan, redoc_url=None,
                  docs_url="/api/docs" if settings.docs_enabled else None,
                  openapi_url="/api/openapi.json" if settings.docs_enabled else None)
    app.add_middleware(CorrelationAndLimitMiddleware, max_upload_bytes=settings.max_upload_bytes)
    install_error_handlers(app)
    app.include_router(api_router)
    return app



def __getattr__(name: str):
    """`uvicorn app.main:app`: la app se crea al pedirla (importar el módulo no lee el entorno)."""
    if name == "app":
        return create_app()
    raise AttributeError(name)
