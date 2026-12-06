"""Playbook tracking, next-move forecast and the action plan (filled in by the playbook layer)."""

from __future__ import annotations

from typing import Any

from app.engine.knowledge import Knowledge
from app.schemas import AnalyzeResponse


def attach(kb: Knowledge, response: AnalyzeResponse, **_: Any) -> None:
    return None
