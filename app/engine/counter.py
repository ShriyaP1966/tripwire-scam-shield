"""Counter-evidence: data-defined reasons a message might be legitimate, shown beside the risks."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from app.engine.entities import Entity
from app.engine.knowledge import CounterRule, Knowledge
from app.engine.urls import UrlReport


@dataclass
class CounterHit:
    """One piece of counter-evidence: a reason the message may be genuine."""

    rule: CounterRule
    spans: list[tuple[int, int]] = field(default_factory=list)
    params: dict[str, str] = field(default_factory=dict)


MAX_PATTERN_SPANS = 4  # highlight at most this many matches of one reassuring phrase


def _blocked(rule: CounterRule, urls: list[UrlReport], fired_categories: set[str], hard_fired: bool) -> bool:
    """True when the message has something that rules this reassurance out."""
    return bool(
        (rule.requires_no_urls and urls)
        or (rule.requires_no_hard and hard_fired)
        or fired_categories.intersection(rule.requires_no_risk_categories)
    )


def _pattern(
    kb: Knowledge, rule: CounterRule, text: str, urls: list[UrlReport], entities: list[Entity]
) -> CounterHit | None:
    """A reassuring phrase, such as the standard "never share your OTP" notice."""
    spans = [m.span() for m in kb.counter_regex[rule.id].finditer(text)][:MAX_PATTERN_SPANS]
    return CounterHit(rule, spans) if spans else None


def _official_urls(
    kb: Knowledge, rule: CounterRule, text: str, urls: list[UrlReport], entities: list[Entity]
) -> CounterHit | None:
    """Every web link points to a brand's official domain and none is risky."""
    web = [u for u in urls if u.scheme != "upi"]
    if not web or not all(u.official_brand and not u.risky for u in web):
        return None
    brands = ", ".join(sorted({u.official_brand or "" for u in web}))
    return CounterHit(rule, [(u.view_start, u.view_end) for u in web], {"brand": brands})


def _known_numbers(
    kb: Knowledge, rule: CounterRule, text: str, urls: list[UrlReport], entities: list[Entity]
) -> CounterHit | None:
    """Every phone number in the message is a known public helpline."""
    phones = [e for e in entities if e.kind == "phone"]
    digits = ["".join(ch for ch in p.value if ch.isdigit()) for p in phones]
    if not phones or not all(d in set(rule.numbers) for d in digits):
        return None
    return CounterHit(rule, [(p.view_start, p.view_end) for p in phones], {"numbers": ", ".join(digits)})


CHECKS: dict[
    str, Callable[[Knowledge, CounterRule, str, list[UrlReport], list[Entity]], CounterHit | None]
] = {
    "pattern": _pattern,
    "official_urls": _official_urls,
    "known_numbers": _known_numbers,
}


def evaluate(
    kb: Knowledge,
    text: str,
    urls: list[UrlReport],
    entities: list[Entity],
    fired_categories: set[str],
    hard_fired: bool,
) -> list[CounterHit]:
    """Find counter-evidence rules that apply, unless a strong risk category forbids them."""
    hits = []
    for rule in kb.counter_rules:
        if _blocked(rule, urls, fired_categories, hard_fired):
            continue
        hit = CHECKS[rule.type](kb, rule, text, urls, entities)
        if hit:
            hits.append(hit)
    return hits
