"""Structured JSON errors. Never echoes user input and never exposes stack traces."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("tripwire")


class ApiError(Exception):
    """An error returned to the client as structured JSON, never with a stack trace."""

    def __init__(self, status: int, code: str, message: str, headers: dict[str, str] | None = None):
        """Store the HTTP status, a stable error code, a safe message and extra headers."""
        self.status, self.code, self.message, self.headers = status, code, message, headers or {}


def error_body(code: str, message: str, **extra: object) -> dict[str, object]:
    """Build the JSON error envelope. It never contains user input."""
    return {"error": {"code": code, "message": message, **extra}}


def install(app: FastAPI) -> None:
    """Register handlers that turn every error into the JSON envelope."""

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(error_body(exc.code, exc.message), status_code=exc.status, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields = [
            {
                "field": ".".join(str(p) for p in err.get("loc", ()) if p != "body"),
                "problem": err.get("msg", "invalid"),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            error_body("invalid_input", "The request is not valid.", fields=fields), status_code=422
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {404: "not_found", 405: "method_not_allowed", 413: "too_large"}.get(
            exc.status_code, "http_error"
        )
        return JSONResponse(error_body(code, str(exc.detail)), status_code=exc.status_code)

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.error("unhandled error rid=%s type=%s", getattr(request.state, "rid", "-"), type(exc).__name__)
        return JSONResponse(
            error_body("internal_error", "Something went wrong. Please try again."), status_code=500
        )
