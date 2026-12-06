"""Extracts phones, UPI IDs, emails, amounts and remote-access apps (masked before they leave)."""

from __future__ import annotations

from dataclasses import dataclass

from app.engine.knowledge import Knowledge
from app.engine.normalise import fold
from app.engine.redact import mask_any


@dataclass(frozen=True)
class Entity:
    """A phone number, UPI id, email, amount or app name found in the message."""

    kind: str  # phone | upi | email | amount | app
    value: str  # normalised raw value (never logged, never returned unmasked for personal kinds)
    masked: str
    view_start: int
    view_end: int


def _overlaps(s: int, e: int, taken: list[tuple[int, int]]) -> bool:
    return any(s < te and ts < e for ts, te in taken)


def _emails(kb: Knowledge, text: str, taken: list[tuple[int, int]]) -> list[Entity]:
    """Email addresses, masked."""
    out = []
    for m in kb.entity_regex["email"].finditer(text):
        value = m.group(0).rstrip(".-")
        end = m.start() + len(value)
        out.append(Entity("email", value, mask_any("email", value), m.start(), end))
        taken.append((m.start(), end))
    return out


def _upis(kb: Knowledge, text: str, taken: list[tuple[int, int]]) -> list[Entity]:
    """UPI ids on a known UPI handle, masked."""
    handles = set(kb.entities.upi_handles)
    out = []
    for m in kb.entity_regex["upi"].finditer(text):
        value = m.group(0)
        if not _overlaps(m.start(), m.end(), taken) and value.split("@", 1)[1] in handles:
            out.append(Entity("upi", value, mask_any("upi", value), m.start(), m.end()))
            taken.append(m.span())
    return out


def _phones(kb: Knowledge, text: str, taken: list[tuple[int, int]], public: frozenset[str]) -> list[Entity]:
    """Phone numbers, masked unless they are public helplines."""
    out = []
    for m in kb.entity_regex["phone"].finditer(text):
        if not _overlaps(m.start(), m.end(), taken):
            value = m.group(0).strip()
            out.append(Entity("phone", value, mask_any("phone", value, public), m.start(), m.end()))
            taken.append(m.span())
    return out


def _amounts(kb: Knowledge, text: str, taken: list[tuple[int, int]]) -> list[Entity]:
    """Money amounts. Not personal, so not masked."""
    return [
        Entity("amount", m.group(0).strip(), m.group(0).strip(), m.start(), m.end())
        for m in kb.entity_regex["amount"].finditer(text)
        if not _overlaps(m.start(), m.end(), taken)
    ]


def _apps(kb: Knowledge, text: str) -> list[Entity]:
    """Remote-access apps scammers ask victims to install."""
    out = []
    for app in kb.entities.remote_apps:
        needle = fold(app)
        start = text.find(needle)
        if start >= 0:
            out.append(Entity("app", app, app, start, start + len(needle)))
    return out


def extract(kb: Knowledge, text: str, public_numbers: frozenset[str]) -> list[Entity]:
    """Extract entities, masking personal values and keeping public helplines visible."""
    taken: list[tuple[int, int]] = []  # emails win over UPI ids, which win over phone numbers
    found = [*_emails(kb, text, taken), *_upis(kb, text, taken), *_phones(kb, text, taken, public_numbers)]
    found += [*_amounts(kb, text, taken), *_apps(kb, text)]
    return sorted(found, key=lambda x: x.view_start)
