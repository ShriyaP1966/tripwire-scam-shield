"""Finds data-defined scam signals in the normalised view."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.engine.knowledge import CompiledSignal, Knowledge

SENTENCE_BREAKS = ".!?\n।"
MAX_SPANS_PER_SIGNAL = 6


@dataclass
class SignalHit:
    """One matched signal and where it matched."""

    signal: CompiledSignal
    spans: list[tuple[int, int]] = field(default_factory=list)  # view spans


def _clause_before(text: str, start: int, width: int, breaks: str) -> str:
    chunk = text[max(0, start - width) : start]
    cut = max(chunk.rfind(b) for b in breaks)
    return chunk[cut + 1 :] if cut >= 0 else chunk


def _clause_after(text: str, end: int, width: int, breaks: str) -> str:
    chunk = text[end : end + width]
    cuts = [i for i in (chunk.find(b) for b in breaks) if i >= 0]
    return chunk[: min(cuts)] if cuts else chunk


def _sentence(text: str, start: int, end: int) -> str:
    left = max(text.rfind(b, 0, start) for b in SENTENCE_BREAKS)
    rights = [i for i in (text.find(b, end) for b in SENTENCE_BREAKS) if i >= 0]
    return text[left + 1 : min(rights) if rights else len(text)]


def is_negated(kb: Knowledge, text: str, start: int, end: int) -> bool:
    """True when a negation word sits just before the match."""
    n = kb.negations
    before = _clause_before(text, start, n.window_before_chars, n.clause_breaks)
    if kb.negation_before and kb.negation_before.search(before):
        return True
    if kb.negation_within and kb.negation_within.search(text[start:end]):
        return True
    after = _clause_after(text, end, n.window_after_chars, n.clause_breaks)
    return bool(kb.negation_after and kb.negation_after.match(after))


def find_signals(kb: Knowledge, text: str) -> list[SignalHit]:
    """Find every signal in the view, skipping negated matches."""
    hits = []
    for sig in kb.signals:
        hit = SignalHit(sig)
        for m in sig.regex.finditer(text):
            s, e = m.span()
            if e <= s:
                continue
            if sig.negatable and is_negated(kb, text, s, e):
                continue
            if sig.exclude and sig.exclude.search(_sentence(text, s, e)):
                continue
            hit.spans.append((s, e))
            if len(hit.spans) >= MAX_SPANS_PER_SIGNAL:
                break
        if hit.spans:
            hits.append(hit)
    return hits
