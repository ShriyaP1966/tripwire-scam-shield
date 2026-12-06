"""Read-only library endpoints: playbooks, damage-control plans, resources and examples."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter

from app.core.errors import ApiError
from app.engine.advice import plan_out, playbook_out, resource_out
from app.engine.extras import bundle
from app.engine.knowledge import get_knowledge

router = APIRouter()
Lang = Literal["en", "hi", "mr"]


@router.get("/api/playbooks")
def playbooks(lang: Lang = "en") -> list[dict[str, Any]]:
    """List every scam playbook in the requested language."""
    ex = bundle(get_knowledge())
    return [playbook_out(ex, pb, lang) for pb in ex.playbooks.values()]


@router.get("/api/playbooks/{playbook_id}")
def playbook(playbook_id: str, lang: Lang = "en") -> dict[str, Any]:
    """Return one playbook by id, or 404."""
    ex = bundle(get_knowledge())
    pb = ex.playbooks.get(playbook_id)
    if pb is None:
        raise ApiError(404, "not_found", "No such playbook.")
    return playbook_out(ex, pb, lang)


@router.get("/api/plans")
def plans(lang: Lang = "en") -> list[dict[str, Any]]:
    """List every damage-control plan in the requested language."""
    ex = bundle(get_knowledge())
    return [plan_out(ex, pid, lang) for pid in ex.plans]


@router.get("/api/resources")
def resources(lang: Lang = "en") -> list[dict[str, Any]]:
    """List the verified helplines and portals."""
    ex = bundle(get_knowledge())
    return [resource_out(r, lang) for r in ex.resources.values()]


@router.get("/api/examples")
def examples(lang: Lang = "en") -> dict[str, Any]:
    """Return the labelled, synthetic example messages."""
    ex = bundle(get_knowledge())
    return {
        "note": ex.examples.note,
        "examples": [
            {
                "id": e.id,
                "label": e.label,
                "kind": e.kind,
                "lang": e.lang,
                "title": e.title.get(lang),
                "text": e.text,
            }
            for e in ex.examples.examples
        ],
    }
