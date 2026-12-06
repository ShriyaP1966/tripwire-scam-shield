"""Single-page app routes.

Serves index.html with versioned asset URLs, the UI string tables, the web app manifest and the
share-target fallback.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache
from typing import Literal
from urllib.parse import parse_qs, quote

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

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
    """index.html with every asset URL stamped with the current asset version."""
    raw = (get_settings().web_dir / "index.html").read_text(encoding="utf-8")
    return raw.replace("__V__", asset_version())


@router.get("/", include_in_schema=False)
@router.get("/index.html", include_in_schema=False)
def index() -> HTMLResponse:
    """Serve the single-page app shell."""
    return HTMLResponse(index_html(), headers={"Cache-Control": "no-cache"})


@router.get("/api/i18n/{lang}")
def strings(lang: Literal["en", "hi", "mr"]) -> JSONResponse:
    """Serve one language's UI string table."""
    kb = get_knowledge()
    return JSONResponse(kb.i18n[lang], headers={"Cache-Control": "public, max-age=300"})


# Colours mirror the light theme tokens in web/css/app.css (--logo and --paper).
THEME_COLOR = "#2b2b29"
BACKGROUND_COLOR = "#f6f6f5"


def _icon(name: str, size: str, purpose: str, version: str) -> dict[str, str]:
    """One PNG icon entry for the manifest, with a versioned URL."""
    return {"src": f"/assets/{name}?v={version}", "sizes": size, "type": "image/png", "purpose": purpose}


@router.get("/manifest.webmanifest", include_in_schema=False)
def manifest() -> JSONResponse:
    """Web app manifest. Names come from the English string table; icons use versioned URLs."""
    en = get_knowledge().i18n["en"]
    v = asset_version()
    doc = {
        "id": "/",
        "name": f"{en['ui.app.name']}: {en['ui.tagline']}",
        "short_name": en["ui.app.name"],
        "description": en["ui.app.description"],
        "lang": "en",
        "start_url": "/#/check",
        "scope": "/",
        "display": "standalone",
        "theme_color": THEME_COLOR,
        "background_color": BACKGROUND_COLOR,
        "icons": [
            _icon("icon-192.png", "192x192", "any", v),
            _icon("icon-512.png", "512x512", "any", v),
            _icon("icon-maskable-512.png", "512x512", "maskable", v),
            {"src": f"/assets/icon.svg?v={v}", "sizes": "any", "type": "image/svg+xml", "purpose": "any"},
        ],
        # Android share sheet: "Share -> Tripwire" opens the shared text in the Check tab.
        # POST keeps the text out of URLs and access logs; the service worker normally handles it.
        "share_target": {
            "action": "/share",
            "method": "POST",
            "enctype": "application/x-www-form-urlencoded",
            "params": {"title": "title", "text": "text", "url": "url"},
        },
    }
    return JSONResponse(doc, media_type="application/manifest+json", headers={"Cache-Control": "no-cache"})


@router.post("/share", include_in_schema=False)
async def share(request: Request) -> RedirectResponse:
    """Fallback for a share that arrives before the service worker is active.

    Same behaviour as web/sw.js: the text is moved into the URL fragment, which is never sent back to
    the server. Nothing is stored or logged; the body is read once and dropped.
    """
    fields = parse_qs((await request.body()).decode("utf-8", "replace"), max_num_fields=10)

    def pick(key: str) -> str:
        return (fields.get(key) or [""])[0].strip()

    parts = [p for p in (pick("text"), pick("url")) if p]
    # Apps often repeat the link inside the text; keep each piece once (same rule as web/sw.js).
    unique = [
        p
        for i, p in enumerate(parts)
        if not any(j != i and p in q and (q != p or j < i) for j, q in enumerate(parts))
    ]
    text = "\n".join(unique or [pick("title")])[: get_settings().max_input_chars]
    target = f"/#/check?share={quote(text, safe='')}" if text else "/#/check"
    return RedirectResponse(target, status_code=303, headers={"Cache-Control": "no-store"})
