from __future__ import annotations

import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from ..obs import logger
from ..services.errors import SAFE_MESSAGES, ApiError


def _cid(request: Request) -> str:
    return request.scope.get("state", {}).get("correlation_id") or str(uuid.uuid4())


def _resp(request: Request, status: int, code: str, details=None, headers=None) -> JSONResponse:
    cid = _cid(request)
    h = {"X-Correlation-ID": cid, **(headers or {})}
    return JSONResponse(
        {"error": {"code": code, "message": SAFE_MESSAGES.get(code, SAFE_MESSAGES["INTERNAL_ERROR"]),
                   "details": details or [], "correlation_id": cid}},
        status_code=status, headers=h)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api(request: Request, exc: ApiError):
        return _resp(request, exc.status, exc.code, exc.details, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _val(request: Request, exc: RequestValidationError):
        errs = exc.errors()
        if any(e.get("type") == "json_invalid" for e in errs):
            return _resp(request, 400, "BAD_REQUEST")
        details = [{"field": ".".join(str(p) for p in e["loc"][1:]) or str(e["loc"][0]), "code": e["type"]}
                   for e in errs]  # sin 'input' ni 'msg': pueden contener datos del usuario
        return _resp(request, 422, "VALIDATION_ERROR", details)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        code = {400: "BAD_REQUEST", 401: "UNAUTHENTICATED", 403: "FORBIDDEN", 404: "NOT_FOUND"}.get(
            exc.status_code, "BAD_REQUEST" if exc.status_code < 500 else "INTERNAL_ERROR")
        return _resp(request, exc.status_code, code)

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        cid = _cid(request)
        logger.error("error no controlado cid=%s tipo=%s", cid, type(exc).__name__)
        return _resp(request, 500, "INTERNAL_ERROR")
