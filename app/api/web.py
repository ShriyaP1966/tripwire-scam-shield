"""Serves the single-page app: index.html with versioned asset URLs, and the UI string tables."""

from __future__ import annotations

import hashlib
from functools import lru_cache
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import HTMLResponse, JSONResponse

from app.core.config import get_settings
from app.engine.knowledge import get_knowledge

router = APIRouter()


@lru_cache(maxsize=1)
def asset_version() -> str:
    """Hash of every web asset, so changed files get new URLs and old ones can be cached for a year."""
    web = get_settings().web_dir
    h = hashlib.sha256()
    for p in sorted(web.rglob("*")):
        if p.is_file():
            h.update(p.relative_to(web).as_posix().encode())
            h.update(p.read_bytes())
    return h.hexdigest()[:12]


@lru_cache(maxsize=1)
def index_html() -> str:
    raw = (get_settings().web_dir / "index.html").read_text(encoding="utf-8")
    return raw.replace("__V__", asset_version())


@router.get("/", include_in_schema=False)
@router.get("/index.html", include_in_schema=False)
def index() -> HTMLResponse:
    return HTMLResponse(index_html(), headers={"Cache-Control": "no-cache"})


@router.get("/api/i18n/{lang}")
def strings(lang: Literal["en", "hi", "mr"]) -> JSONResponse:
    kb = get_knowledge()
    return JSONResponse(kb.i18n[lang], headers={"Cache-Control": "public, max-age=300"})
