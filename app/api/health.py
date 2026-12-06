"""Liveness endpoint used by Render's health check."""

from __future__ import annotations

from fastapi import APIRouter

from app import ENGINE_VERSION

router = APIRouter()


@router.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "engine_version": ENGINE_VERSION}
