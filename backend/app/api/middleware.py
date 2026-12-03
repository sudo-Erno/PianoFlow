"""Middleware ASGI puro: correlación + corte temprano de cuerpos de carga demasiado grandes."""

from __future__ import annotations

import json
import uuid

from ..obs import correlation_id_var
from ..services.errors import SAFE_MESSAGES

UPLOAD_PATH = "/api/v1/uploads"
INSPECT_PATH = "/api/v1/admin/recipes/inspect-excel"
OVERHEAD = 1024 * 1024  # multipart: campos + boundaries
ADMIN_PREFIX = "/api/v1/admin/"
ADMIN_BODY_LIMIT = 512 * 1024 + 4096  # definición de receta (512 KB) + envoltorio
MAX_JSON_DEPTH = 32


def json_depth_exceeds(body: bytes, limit: int = MAX_JSON_DEPTH) -> bool:
    """Profundidad de anidado sin parsear (json.loads/pydantic recursivos fallarían con 10k niveles)."""
    depth = 0
    in_str = esc = False
    for b in body:
        if in_str:
            if esc:
                esc = False
            elif b == 0x5C:
                esc = True
            elif b == 0x22:
                in_str = False
        elif b == 0x22:
            in_str = True
        elif b in (0x5B, 0x7B):
            depth += 1
            if depth > limit:
                return True
        elif b in (0x5D, 0x7D):
            depth -= 1
    return False


def error_body(code: str, cid: str, details: list | None = None) -> bytes:
    return json.dumps({"error": {"code": code, "message": SAFE_MESSAGES.get(code, ""), "details": details or [],
                                 "correlation_id": cid}}).encode()


def _invalid(status: int, cid: str, code: str, message_es: str) -> tuple[int, bytes]:
    return status, error_body("RECIPE_INVALID", cid, [{"path": "", "code": code, "message_es": message_es}])


class CorrelationAndLimitMiddleware:
    async def _admin_json(self, scope, receive, send, cid: str) -> None:
        """Tope de cuerpo y de profundidad para las definiciones de receta, antes de parsear."""
        async def reply(status: int, body: bytes) -> None:
            await send({"type": "http.response.start", "status": status, "headers": [
                (b"content-type", b"application/json"), (b"x-correlation-id", cid.encode())]})
            await send({"type": "http.response.body", "body": body})

        cl = next((v for k, v in scope["headers"] if k == b"content-length"), None)
        if cl is not None and cl.isdigit() and int(cl) > ADMIN_BODY_LIMIT:
            await reply(*_invalid(413, cid, "limit_exceeded", "La definición es demasiado grande."))
            return
        chunks: list[bytes] = []
        size = 0
        while True:
            msg = await receive()
            if msg["type"] == "http.disconnect":
                return
            chunk = msg.get("body", b"")
            size += len(chunk)
            if size > ADMIN_BODY_LIMIT:
                await reply(*_invalid(413, cid, "limit_exceeded", "La definición es demasiado grande."))
                return
            chunks.append(chunk)
            if not msg.get("more_body"):
                break
        body = b"".join(chunks)
        if json_depth_exceeds(body):
            await reply(*_invalid(422, cid, "limit_exceeded", "La definición tiene demasiados niveles anidados."))
            return
        sent = {"v": False}

        async def replay():
            if not sent["v"]:
                sent["v"] = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() != b"x-correlation-id"]
                headers.append((b"x-correlation-id", cid.encode()))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, replay, send_wrapper)

    def __init__(self, app, max_upload_bytes: int) -> None:
        self.app = app
        self.limit = max_upload_bytes + OVERHEAD

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        cid = str(uuid.uuid4())  # nunca se acepta el del cliente (inyección en logs)
        scope.setdefault("state", {})["correlation_id"] = cid
        token = correlation_id_var.set(cid)
        too_large = {"v": False}
        guarded = scope["method"] == "POST" and scope["path"] in (UPLOAD_PATH, INSPECT_PATH)

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                if too_large["v"]:
                    message = {"type": "http.response.start", "status": 413,
                               "headers": [(b"content-type", b"application/json")]}
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() != b"x-correlation-id"]
                headers.append((b"x-correlation-id", cid.encode()))
                if too_large["v"]:  # el cuerpo original se reemplaza (ver abajo)
                    headers = [(k, v) for k, v in headers if k.lower() != b"content-length"]
                message = {**message, "headers": headers}
            elif message["type"] == "http.response.body" and too_large["v"]:
                if message.get("more_body"):
                    return
                message = {"type": "http.response.body", "body": error_body(
                    "FILE_TOO_LARGE", cid, [{"field": "file", "code": "FILE_TOO_LARGE"}])}
            await send(message)

        if not guarded and scope["method"] in ("POST", "PUT") and scope["path"].startswith(ADMIN_PREFIX):
            await self._admin_json(scope, receive, send, cid)
            correlation_id_var.reset(token)
            return

        if guarded:
            cl = next((v for k, v in scope["headers"] if k == b"content-length"), None)
            if cl is not None and cl.isdigit() and int(cl) > self.limit:
                too_large["v"] = True
                await send_wrapper({"type": "http.response.start", "status": 413, "headers": []})
                await send_wrapper({"type": "http.response.body", "body": b""})
                correlation_id_var.reset(token)
                return
            seen = {"n": 0}

            async def receive_wrapper():
                msg = await receive()
                if msg["type"] == "http.request":
                    seen["n"] += len(msg.get("body", b""))
                    if seen["n"] > self.limit:
                        too_large["v"] = True
                        return {"type": "http.disconnect"}
                return msg

            try:
                await self.app(scope, receive_wrapper, send_wrapper)
            finally:
                correlation_id_var.reset(token)
            return
        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            correlation_id_var.reset(token)
