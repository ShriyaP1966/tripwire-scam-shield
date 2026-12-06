"""Loads the knowledge that sits on top of the risk engine (playbooks, plans, resources, examples)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.engine.knowledge import Knowledge


def load_into(kb: Knowledge, data_dir: Path) -> None:
    """Filled in by the playbook layer; the risk engine does not depend on it."""
    return None
