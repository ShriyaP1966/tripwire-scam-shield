"""GET /api/meta: versions, data inventory and source dates."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app import ENGINE_VERSION
from app.core.config import get_settings
from app.engine.knowledge import get_knowledge

router = APIRouter()


@router.get("/api/meta")
def meta() -> dict[str, Any]:
    """Versions, context options and resource dates the front end needs at start-up."""
    kb = get_knowledge()
    s = get_settings()
    out: dict[str, Any] = {
        "engine_version": ENGINE_VERSION,
        "data_version": kb.data_version,
        "max_input_chars": s.max_input_chars,
        "languages": list(kb.i18n),
        "context": {k: list(v) for k, v in kb.context.fields.items()},
        "counts": {
            "signals": len(kb.signals),
            "categories": len(kb.categories),
            "url_rules": len(kb.url_rules.rules),
            "brands": len(kb.brands),
        },
    }
    for key, value in kb.extras.items():
        if key.startswith("meta_"):
            out[key[5:]] = value
    return out
