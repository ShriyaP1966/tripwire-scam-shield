"""The analysis pipeline.

input -> normalise -> guard (flag + mask) -> entities -> signals -> URLs -> email headers
      -> counter-evidence -> context -> scoring -> (playbook, advice) -> response

Every output is computed from the user's input and the data files. Nothing is stored or logged.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from collections import OrderedDict
from dataclasses import dataclass

from app import ENGINE_VERSION
from app.engine import counter as counter_mod
from app.engine import email_headers, guard, signals, urls
from app.engine.entities import extract as extract_entities
from app.engine.i18n import t
from app.engine.knowledge import Knowledge, get_knowledge
from app.engine.normalise import build_view, count_letters, count_words
from app.engine.scoring import Line, aggregate, aggregate_counter, to_score
from app.schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    CounterOut,
    EntityOut,
    Evidence,
    GuardOut,
    LanguageOut,
    LedgerItem,
    Span,
    Tactic,
    UrlFindingOut,
    UrlOut,
    Verdict,
)

DEVA_WORD = re.compile(r"[ऀ-ॣ०-ॿ]{1,40}")
LATIN_WORD = re.compile(r"[a-z]{1,40}")
DEVA_CHAR = re.compile(r"[ऀ-ॿ]")
LATIN_CHAR = re.compile(r"[a-zA-Z]")
EMAIL_HEADER = re.compile(r"^(?:from|to|subject|reply-to|date|return-path)\s{0,3}:", re.MULTILINE)
CHAT_LINE = re.compile(
    r"^\s{0,3}(?:\[?\d{1,2}[:/.]\d{1,2}[^\]\n]{0,25}\]?\s{0,3}-?\s{0,3})?[^\n:]{1,30}:\s", re.MULTILINE
)
CACHE_SIZE = 256


class ContextError(ValueError):
    pass


# ---------------------------------------------------------------- helpers


def resolve_context(kb: Knowledge, ctx: dict[str, str | None]) -> dict[str, str]:
    out = {}
    for name, allowed in kb.context.fields.items():
        value = ctx.get(name) or kb.context.defaults[name]
        if value not in allowed:
            raise ContextError(f"context.{name} must be one of: {', '.join(allowed)}")
        out[name] = value
    return out


def detect_language(kb: Knowledge, text: str) -> str:
    deva = len(DEVA_CHAR.findall(text))
    latin = len(LATIN_CHAR.findall(text))
    cfg = kb.languages
    if deva and deva / (deva + latin) > cfg.devanagari_ratio:
        words = set(DEVA_WORD.findall(text))
        mr = len(words & set(cfg.markers["mr"]))
        hi = len(words & set(cfg.markers["hi"]))
        return "mr" if mr > hi else "hi"
    words = set(LATIN_WORD.findall(text.lower()))
    if len(words & set(cfg.markers["hinglish"])) >= cfg.hinglish_min_markers:
        return "hinglish"
    return "en"


def detect_kind(kb: Knowledge, view_text: str) -> str:
    stripped = view_text.strip()
    if stripped and " " not in stripped and "\n" not in stripped and urls.extract_urls(kb, stripped):
        return "url"
    if len(EMAIL_HEADER.findall(view_text)) >= 2:
        return "email"
    if len(CHAT_LINE.findall(view_text)) >= 3:
        return "chat"
    return "sms"


@dataclass
class Scored:
    lines: list[Line]
    counter_lines: list[Line]
    logit: float
    score: int


def score_lines(
    kb: Knowledge,
    groups: dict[str, list[Line]],
    counter: list[Line],
    guarded: bool,
    hard: bool,
    exclude: str | None = None,
) -> Scored:
    """Pure scoring over prepared lines. `exclude` drops one line id (used for the counterfactual)."""
    sc = kb.scoring
    dec = sc.ledger_decimals
    prior = Line("prior", "prior", "prior", "ledger.prior", sc.prior, value=round(sc.prior, dec))
    out: list[Line] = [prior]
    total = prior.value
    for cat, lines in groups.items():
        lines = [Line(**{**ln.__dict__}) for ln in lines if ln.id != exclude]
        if not lines:
            continue
        if cat in kb.categories:
            c = kb.categories[cat]
            total += aggregate(lines, c.cap, c.decay, dec)
        elif cat == kb.url_rules.category:
            total += aggregate(lines, kb.url_rules.cap, kb.url_rules.decay, dec)
        elif cat == kb.email_rules.category:
            total += aggregate(lines, kb.email_rules.cap, kb.email_rules.decay, dec)
        else:  # guard, context: plain sums
            total += aggregate(lines, None, 1.0, dec)
        out.extend(lines)

    counter = [Line(**{**ln.__dict__}) for ln in counter if ln.id != exclude]
    if guarded:
        for ln in counter:
            ln.value, ln.suppressed = 0.0, "guard"
    elif hard and sc.hard_demand_counter_cap <= 0:
        for ln in counter:
            ln.value, ln.suppressed = 0.0, "hard_demand"
    else:
        cap = sc.hard_demand_counter_cap if hard else sc.counter_cap
        total += aggregate_counter(counter, cap, dec)
    logit = round(total, dec)
    score = min(sc.score_ceiling, max(sc.score_floor, to_score(logit)))
    return Scored(out, counter, logit, score)


def _band(kb: Knowledge, score: int) -> str:
    for b in kb.scoring.bands:
        if score >= b.min_score:
            return b.id
    return kb.scoring.bands[-1].id


# ---------------------------------------------------------------- pipeline


def _cache_key(req: AnalyzeRequest, ctx: dict[str, str]) -> str:
    blob = json.dumps([req.text, req.kind, req.language, ctx], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


_cache: OrderedDict[str, AnalyzeResponse] = OrderedDict()
_lock = threading.Lock()


def analyse(req: AnalyzeRequest, kb: Knowledge | None = None) -> AnalyzeResponse:
    kb = kb or get_knowledge()
    ctx = resolve_context(kb, req.context.model_dump())
    key = _cache_key(req, ctx)
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key].model_copy(deep=True)
    result = _analyse(kb, req, ctx)
    with _lock:
        _cache[key] = result
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)
    return result.model_copy(deep=True)


def _analyse(kb: Knowledge, req: AnalyzeRequest, ctx: dict[str, str]) -> AnalyzeResponse:
    original = req.text
    view = build_view(original)
    detected = detect_language(kb, original)
    ui = req.language if req.language != "auto" else kb.languages.ui_language_for[detected]  # type: ignore[index]
    kind = req.kind if req.kind != "auto" else detect_kind(kb, view.text)

    def tr(key: str, params: dict[str, str] | None = None) -> str:
        return t(kb, ui, key, params)

    def ospans(spans: list[tuple[int, int]]) -> list[Span]:
        return [Span(start=s, end=e) for s, e in (view.span(a, b) for a, b in spans)]

    # 1. guard, then mask flagged spans for every later stage
    flags = guard.detect(kb, view)
    text = guard.mask(view.text, flags)

    # 2. extraction
    public_numbers = frozenset(n for r in kb.counter_rules for n in r.numbers)
    entities = extract_entities(kb, text, public_numbers)
    hits = signals.find_signals(kb, text)
    mentioned = urls.mentioned_brands(kb, text)
    reports = [urls.analyse_url(kb, raw, s, e, mentioned) for raw, s, e in urls.extract_urls(kb, text)]
    email_found = email_headers.analyse(kb, text)

    fired_categories = {h.signal.category for h in hits}
    hard = any(h.signal.hard for h in hits)
    counter_hits = counter_mod.evaluate(kb, text, reports, entities, fired_categories, hard)

    # 3. ledger lines
    groups: dict[str, list[Line]] = {}
    for h in hits:
        groups.setdefault(h.signal.category, []).append(
            Line(
                f"signal:{h.signal.id}",
                "signal",
                h.signal.category,
                f"signal.{h.signal.id}",
                h.signal.weight,
                spans=h.spans,
            )
        )
    url_cat = kb.url_rules.category
    by_rule: dict[str, Line] = {}
    for rep in reports:
        for f in rep.findings:
            ln = by_rule.get(f.rule)
            if ln is None:
                ln = Line(
                    f"url:{f.rule}",
                    "url",
                    url_cat,
                    f"url.{f.rule}",
                    kb.url_rules.rules[f.rule],
                    dict(f.params),
                )
                by_rule[f.rule] = ln
            ln.spans.append((rep.view_start, rep.view_end))
    if by_rule:
        groups[url_cat] = list(by_rule.values())
    email_cat = kb.email_rules.category
    seen_email: dict[str, Line] = {}
    for f in email_found:
        if f.rule not in seen_email:
            seen_email[f.rule] = Line(
                f"email:{f.rule}",
                "email",
                email_cat,
                f"email.{f.rule}",
                kb.email_rules.rules[f.rule],
                dict(f.params),
            )  # type: ignore[index]
        seen_email[f.rule].spans.append((f.view_start, f.view_end))
    if seen_email:
        groups[email_cat] = list(seen_email.values())
    if flags:
        groups["guard"] = [
            Line(
                "guard",
                "guard",
                "guard",
                "guard.label",
                kb.guard.weight,
                spans=[(f.view_start, f.view_end) for f in flags],
            )
        ]
    counter_lines: list[Line] = []
    for m in kb.context.modifiers:
        if ctx[m.field] != m.value:
            continue
        if m.weight > 0:
            groups.setdefault("context", []).append(
                Line(f"context:{m.id}", "context", "context", f"context.{m.id}", m.weight)
            )
        else:
            counter_lines.append(Line(f"context:{m.id}", "context", "context", f"context.{m.id}", -m.weight))
    for ch in counter_hits:
        counter_lines.append(
            Line(
                f"counter:{ch.rule.id}",
                "counter",
                "counter",
                f"counter.{ch.rule.id}",
                ch.rule.weight,
                dict(ch.params),
                list(ch.spans),
            )
        )

    scored = score_lines(kb, groups, counter_lines, bool(flags), hard)
    risk_lines = sorted(
        [ln for ln in scored.lines if ln.kind != "prior" and ln.value > 0], key=lambda ln: -ln.value
    )

    # 4. band, uncertainty, reasons
    words, letters = count_words(original), count_letters(original)
    ins = kb.scoring.insufficient
    if not risk_lines and not reports and (words < ins.min_words or letters < ins.min_letters):
        band = "insufficient"
    else:
        band = _band(kb, scored.score)
    thresholds = [b.min_score for b in kb.scoring.bands if b.min_score > 0]
    borderline = any(abs(scored.score - th) <= kb.scoring.borderline_margin for th in thresholds)
    risk_cats = {ln.category for ln in risk_lines}
    if band == "insufficient" or borderline:
        uncertainty = "high"
    elif (len(risk_cats) == 1 and band != "no_strong_signs") or (
        band == "no_strong_signs" and scored.score >= 25
    ):
        uncertainty = "medium"
    else:
        uncertainty = "low"

    def label_of(ln: Line) -> str:
        return tr(ln.key, ln.params)

    active_counter = [c for c in scored.counter_lines if not c.suppressed]
    if len(risk_lines) >= 2:
        reason = tr("reason.two", {"a": label_of(risk_lines[0]), "b": label_of(risk_lines[1])})
    elif risk_lines:
        reason = tr("reason.one", {"a": label_of(risk_lines[0])})
    elif active_counter:
        reason = tr("reason.counter_only", {"a": label_of(active_counter[0])})
    else:
        reason = tr("reason.none")

    if band == "insufficient":
        change = tr("change.need_more")
    elif band == "no_strong_signs":
        change = tr("change.would_raise")
    else:
        top = risk_lines[0]
        alt = score_lines(kb, groups, counter_lines, bool(flags), hard, exclude=top.id)
        change = tr("change.without_top", {"label": label_of(top), "score": str(alt.score)})

    verdict = Verdict(
        band=band,  # type: ignore[arg-type]
        label=tr(f"band.{band}"),
        summary=tr(f"band.{band}.summary"),
        score=scored.score,
        logit=scored.logit,
        uncertainty=uncertainty,  # type: ignore[arg-type]
        uncertainty_label=tr(f"uncertainty.{uncertainty}"),
        reason=reason,
        what_would_change=change,
    )

    # 5. presentation
    ledger = [
        LedgerItem(
            id=ln.id,
            kind=ln.kind,
            category=ln.category,
            label=label_of(ln),
            weight=ln.weight,
            value=ln.value,
            suppressed=ln.suppressed,
            spans=ospans(ln.spans),
        )
        for ln in [scored.lines[0], *sorted(scored.lines[1:], key=lambda x: -x.value), *scored.counter_lines]
    ]
    evidence = []
    for ln in [*scored.lines[1:], *scored.counter_lines]:
        for sp in ospans(ln.spans):
            evidence.append(Evidence(start=sp.start, end=sp.end, kind=ln.kind, ref=ln.id, label=label_of(ln)))
    evidence.sort(key=lambda e: (e.start, -e.end))

    tactics = []
    for cat in kb.categories:
        lines = [ln for ln in scored.lines if ln.kind == "signal" and ln.category == cat]
        if lines:
            tactics.append(
                Tactic(
                    category=cat,
                    label=tr(f"category.{cat}.label"),
                    why=tr(f"category.{cat}.why"),
                    signals=[label_of(ln) for ln in lines],
                    contribution=round(sum(ln.value for ln in lines), 3),
                )
            )
    tactics.sort(key=lambda x: -x.contribution)

    url_out = []
    for rep in reports:
        s, e = view.span(rep.view_start, rep.view_end)
        url_out.append(
            UrlOut(
                host=rep.host,
                start=s,
                end=e,
                official_brand=rep.official_brand,
                findings=[
                    UrlFindingOut(rule=f.rule, label=tr(f"url.{f.rule}", f.params)) for f in rep.findings
                ],
            )
        )

    ent_out = []
    for ent in entities:
        s, e = view.span(ent.view_start, ent.view_end)
        ent_out.append(EntityOut(kind=ent.kind, masked=ent.masked, start=s, end=e))

    counter_out = [
        CounterOut(
            id=c.id,
            label=label_of(c),
            why=tr(f"{c.key}.why") if c.kind == "counter" else "",
            value=c.value,
            suppressed=c.suppressed,
        )
        for c in scored.counter_lines
    ]
    guard_out = GuardOut(
        flagged=bool(flags),
        rules=sorted({f.rule_id for f in flags}),
        label=tr("guard.why") if flags else None,
        spans=ospans([(f.view_start, f.view_end) for f in flags]),
    )

    response = AnalyzeResponse(
        verdict=verdict,
        ledger=ledger,
        evidence=evidence,
        tactics=tactics,
        entities=ent_out,
        url_findings=url_out,
        email_findings=[
            UrlFindingOut(rule=f.rule, label=tr(f"email.{f.rule}", f.params)) for f in email_found
        ],
        counter_evidence=counter_out,
        guard=guard_out,
        kind=kind,  # type: ignore[arg-type]
        language=LanguageOut(detected=detected, ui=ui),  # type: ignore[arg-type]
        context=ctx,
        engine_version=ENGINE_VERSION,
        data_version=kb.data_version,
    )

    from app.engine import advice  # playbooks, forecast, advice, damage control, verifier

    advice.attach(kb, response, hits=hits, reports=reports, entities=entities, view_text=text, ui=ui)
    return response
