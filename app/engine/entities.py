"""Extracts phones, UPI IDs, emails, amounts and remote-access apps (masked before they leave)."""

from __future__ import annotations

from dataclasses import dataclass

from app.engine.knowledge import Knowledge
from app.engine.normalise import fold
from app.engine.redact import mask_any


@dataclass(frozen=True)
class Entity:
    kind: str  # phone | upi | email | amount | app
    value: str  # normalised raw value (never logged, never returned unmasked for personal kinds)
    masked: str
    view_start: int
    view_end: int


def _overlaps(s: int, e: int, taken: list[tuple[int, int]]) -> bool:
    return any(s < te and ts < e for ts, te in taken)


def extract(kb: Knowledge, text: str, public_numbers: frozenset[str]) -> list[Entity]:
    out: list[Entity] = []
    taken: list[tuple[int, int]] = []
    rx = kb.entity_regex

    for m in rx["email"].finditer(text):
        value = m.group(0).rstrip(".-")
        e = m.start() + len(value)
        out.append(Entity("email", value, mask_any("email", value), m.start(), e))
        taken.append((m.start(), e))

    handles = set(kb.entities.upi_handles)
    for m in rx["upi"].finditer(text):
        if _overlaps(m.start(), m.end(), taken):
            continue
        value = m.group(0)
        if value.split("@", 1)[1] in handles:
            out.append(Entity("upi", value, mask_any("upi", value), m.start(), m.end()))
            taken.append(m.span())

    for m in rx["phone"].finditer(text):
        if _overlaps(m.start(), m.end(), taken):
            continue
        value = m.group(0).strip()
        out.append(Entity("phone", value, mask_any("phone", value, public_numbers), m.start(), m.end()))
        taken.append(m.span())

    for m in rx["amount"].finditer(text):
        if not _overlaps(m.start(), m.end(), taken):
            out.append(Entity("amount", m.group(0).strip(), m.group(0).strip(), m.start(), m.end()))

    for app in kb.entities.remote_apps:
        needle = fold(app)
        start = text.find(needle)
        if start >= 0:
            out.append(Entity("app", app, app, start, start + len(needle)))
    return sorted(out, key=lambda x: x.view_start)
