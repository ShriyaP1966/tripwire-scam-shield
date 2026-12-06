"""Liveness endpoint used by Render's health check."""

from __future__ import annotations

from fastapi import APIRouter

from app import ENGINE_VERSION

router = APIRouter()


@router.get("/api/health")
def health() -> dict[str, str]:
    """Liveness check used by Render and the uptime ping."""
    return {"status": "ok", "engine_version": ENGINE_VERSION}
