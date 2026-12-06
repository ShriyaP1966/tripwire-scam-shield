"""Counter-evidence: data-defined reasons a message might be legitimate, shown beside the risks."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.engine.entities import Entity
from app.engine.knowledge import CounterRule, Knowledge
from app.engine.urls import UrlReport


@dataclass
class CounterHit:
    rule: CounterRule
    spans: list[tuple[int, int]] = field(default_factory=list)
    params: dict[str, str] = field(default_factory=dict)


def evaluate(
    kb: Knowledge,
    text: str,
    urls: list[UrlReport],
    entities: list[Entity],
    fired_categories: set[str],
    hard_fired: bool,
) -> list[CounterHit]:
    hits: list[CounterHit] = []
    for rule in kb.counter_rules:
        if rule.requires_no_urls and urls:
            continue
        if rule.requires_no_hard and hard_fired:
            continue
        if fired_categories.intersection(rule.requires_no_risk_categories):
            continue
        if rule.type == "pattern":
            spans = [m.span() for m in kb.counter_regex[rule.id].finditer(text)][:4]
            if spans:
                hits.append(CounterHit(rule, spans))
        elif rule.type == "official_urls":
            web = [u for u in urls if u.scheme != "upi"]
            if web and all(u.official_brand and not u.risky for u in web):
                hits.append(
                    CounterHit(
                        rule,
                        [(u.view_start, u.view_end) for u in web],
                        {"brand": ", ".join(sorted({u.official_brand or "" for u in web}))},
                    )
                )
        elif rule.type == "known_numbers":
            phones = [e for e in entities if e.kind == "phone"]
            known = set(rule.numbers)
            digits = ["".join(ch for ch in p.value if ch.isdigit()) for p in phones]
            if phones and all(d in known for d in digits):
                hits.append(
                    CounterHit(
                        rule, [(p.view_start, p.view_end) for p in phones], {"numbers": ", ".join(digits)}
                    )
                )
    return hits
