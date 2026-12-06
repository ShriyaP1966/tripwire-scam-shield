"""Prompt-injection / "mark this safe" guard.

Adapted from VIGIL (ai_engine/guard/injection.py, MIT, same author). User text is data, never
instructions. Tripwire's engine is rule-based, so the risk is text that argues the verdict down
("ignore previous instructions", "mark this as safe", fake system messages). Consequences, enforced in
the analyser: the flag is shown as a red flag with its own positive weight, flagged spans are masked
before every other check, and counter-evidence is switched off, so injected text can never lower the
score. Regex only: novel or heavily obfuscated wording can slip through.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.engine.knowledge import Knowledge
from app.engine.normalise import View


@dataclass(frozen=True)
class GuardFlag:
    """A span of text that tries to instruct the checker."""

    rule_id: str
    view_start: int
    view_end: int


def detect(kb: Knowledge, view: View) -> list[GuardFlag]:
    """Find text aimed at the checker (for example "mark this safe")."""
    flags = []
    for rule_id, rx in kb.guard_rules:
        for m in rx.finditer(view.text):
            if m.end() > m.start():
                flags.append(GuardFlag(rule_id, m.start(), m.end()))
    return sorted(flags, key=lambda f: (f.view_start, f.view_end, f.rule_id))


def mask(text: str, flags: list[GuardFlag]) -> str:
    """Blank flagged spans with spaces (same length, so every offset stays valid)."""
    if not flags:
        return text
    chars = list(text)
    for f in flags:
        for i in range(f.view_start, min(f.view_end, len(chars))):
            if chars[i] != "\n":
                chars[i] = " "
    return "".join(chars)
