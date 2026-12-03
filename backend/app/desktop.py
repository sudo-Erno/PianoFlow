"""Local runtime used by the portable Windows launcher."""

from __future__ import annotations

import argparse
import asyncio
import logging
import socket
from pathlib import Path

import uvicorn
from fastapi import HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import URL
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .main import create_app
from .settings import Settings


def desktop_app(bundle: Path, data_dir: Path):
    """Keep the desktop configuration separate from shared/server deployments."""
    settings = Settings(
        env="development", dev_auth=True, job_backend="thread", auto_migrate=True,
        database_url=URL.create("sqlite", database=str(data_dir / "pianoflow.db")).render_as_string(),
        storage_dir=data_dir / "storage", recipes_dir=bundle / "recipes" / "examples",
    )
    app = create_app(settings)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])

    @app.middleware("http")
    async def local_origin(request: Request, call_next):
        origin = request.headers.get("origin")
        if origin and origin != f"http://{request.headers.get('host')}":
            from fastapi.responses import JSONResponse

            return JSONResponse({"detail": "Origen no permitido"}, status_code=403)
        return await call_next(request)

    web = bundle / "web"
    if not (web / "index.html").is_file():
        raise FileNotFoundError("No se encontró la interfaz de PianoFlow. Extraé el ZIP completo.")
    app.mount("/assets", StaticFiles(directory=web / "assets"), name="desktop-assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        # Unknown API paths must keep returning 404, including mistyped mutations.
        if path == "api" or path.startswith("api/") or "." in path:
            raise HTTPException(status_code=404)
        return FileResponse(web / "index.html", headers={"Cache-Control": "no-store"})

    return app


async def serve(bundle: Path, data_dir: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    port_file = data_dir / "port.txt"
    stop_file = data_dir / "stop"
    port_file.unlink(missing_ok=True)
    # Bind once and hand the same socket to Uvicorn, avoiding port-selection races.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(
            desktop_app(bundle, data_dir), host="127.0.0.1", port=port,
            loop="asyncio", http="h11", ws="none", access_log=False,
            log_config=None, proxy_headers=False,
        ))

        async def control() -> None:
            while not server.started:
                if server.should_exit:
                    return
                await asyncio.sleep(0.1)
            pending = data_dir / "port.tmp"
            pending.write_text(str(port), encoding="ascii")
            pending.replace(port_file)
            while not server.should_exit:
                if stop_file.exists():
                    server.should_exit = True
                    return
                await asyncio.sleep(0.2)

        task = asyncio.create_task(control())
        try:
            await server.serve(sockets=[sock])
            if not server.started:
                raise RuntimeError("PianoFlow no pudo iniciar")
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            port_file.unlink(missing_ok=True)
            stop_file.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, required=True)
    args = parser.parse_args()
    args.data_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    asyncio.run(serve(Path(__file__).resolve().parents[2], args.data_dir.resolve()))


if __name__ == "__main__":
    main()
