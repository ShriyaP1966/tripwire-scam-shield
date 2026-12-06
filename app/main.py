"""Application factory: API routes, middleware and the static web app."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

from app import ENGINE_VERSION
from app.api import analyze, health, library, meta, web
from app.core import errors
from app.core.bodylimit import BodyLimitMiddleware
from app.core.config import get_settings
from app.core.logging import RequestLogMiddleware, configure
from app.core.security import SecurityHeadersMiddleware
from app.engine.knowledge import get_knowledge


def create_app() -> FastAPI:
    """Build the FastAPI app: middleware, routes and the static web app."""
    settings = get_settings()
    configure(settings.log_level)
    get_knowledge()  # validate and compile every data file now: a bad file stops the boot
    app = FastAPI(
        title="Tripwire",
        version=ENGINE_VERSION,
        docs_url=None if settings.is_production else "/api/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/api/openapi.json",
    )
    errors.install(app)
    # 9 bytes per character covers the worst encoding a full-length message can arrive in: UTF-8 that is
    # percent-encoded (a shared Hindi text on /share). The character limit itself is enforced per route.
    app.add_middleware(BodyLimitMiddleware, max_bytes=settings.max_input_chars * 9 + 4096)
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(RequestLogMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    app.include_router(health.router)
    app.include_router(meta.router)
    app.include_router(analyze.router)
    app.include_router(library.router)
    app.include_router(web.router)
    app.mount("/", StaticFiles(directory=settings.web_dir, html=True), name="web")
    return app


app = create_app()
