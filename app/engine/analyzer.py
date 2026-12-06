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
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial
from typing import cast

from app import ENGINE_VERSION
from app.engine import advice, email_headers, guard, signals, urls
from app.engine import counter as counter_mod
from app.engine.entities import Entity
from app.engine.entities import extract as extract_entities
from app.engine.i18n import t
from app.engine.knowledge import Knowledge, get_knowledge
from app.engine.normalise import View, build_view, count_letters, count_words
from app.engine.scoring import Line, aggregate, aggregate_counter, to_score
from app.schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    BandId,
    CounterOut,
    EntityOut,
    Evidence,
    GuardOut,
    KindId,
    LangId,
    LanguageOut,
    LedgerItem,
    Span,
    Tactic,
    UncertaintyId,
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
    """Raised when a context value is not one of the allowed options."""

    pass


# ---------------------------------------------------------------- helpers


def resolve_context(kb: Knowledge, ctx: dict[str, str | None]) -> dict[str, str]:
    """Validate the user's context answers against data/context.json and fill defaults."""
    out: dict[str, str] = {}
    for name, allowed in kb.context.fields.items():
        value = ctx.get(name) or kb.context.defaults[name]
        if value not in allowed:
            raise ContextError(f"context.{name} must be one of: {', '.join(allowed)}")
        out[name] = value
    return out


def detect_language(kb: Knowledge, text: str) -> LangId:
    """Pick en, hi, mr or hinglish from the script and the Hinglish word list."""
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
    """Guess sms, email, chat or url when the user chose auto."""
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
    """Intermediate result: the scored ledger plus everything later steps need."""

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
    """Analyse a request end to end, using the result cache."""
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


# ---------------------------------------------------------------- 1. find


Translate = Callable[[str, "dict[str, str] | None"], str]


@dataclass
class Findings:
    """Everything detected in one message, before scoring."""

    view: View
    text: str  # the view text with guard-flagged spans masked
    flags: list[guard.GuardFlag]
    entities: list[Entity]
    hits: list[signals.SignalHit]
    reports: list[urls.UrlReport]
    email_found: list[email_headers.EmailFinding]
    counter_hits: list[counter_mod.CounterHit]
    hard: bool


def _find(kb: Knowledge, original: str) -> Findings:
    """Run guard, entity, signal, URL, email-header and counter-evidence detection."""
    view = build_view(original)
    flags = guard.detect(kb, view)
    text = guard.mask(view.text, flags)  # later stages never see text aimed at the checker
    public_numbers = frozenset(n for r in kb.counter_rules for n in r.numbers)
    entities = extract_entities(kb, text, public_numbers)
    hits = signals.find_signals(kb, text)
    mentioned = urls.mentioned_brands(kb, text)
    reports = [urls.analyse_url(kb, raw, s, e, mentioned) for raw, s, e in urls.extract_urls(kb, text)]
    hard = any(h.signal.hard for h in hits)
    fired_categories = {h.signal.category for h in hits}
    counter_hits = counter_mod.evaluate(kb, text, reports, entities, fired_categories, hard)
    return Findings(
        view, text, flags, entities, hits, reports, email_headers.analyse(kb, text), counter_hits, hard
    )


# ---------------------------------------------------------------- 2. ledger lines


def _rule_lines(
    kind: str, category: str, weights: Mapping[str, float], found: list[tuple[str, dict[str, str], int, int]]
) -> list[Line]:
    """One line per rule (URL or email), with every span where that rule fired."""
    by_rule: dict[str, Line] = {}
    for rule, params, start, end in found:
        if rule not in by_rule:
            by_rule[rule] = Line(
                f"{kind}:{rule}", kind, category, f"{kind}.{rule}", weights[rule], dict(params)
            )
        by_rule[rule].spans.append((start, end))
    return list(by_rule.values())


def _risk_groups(kb: Knowledge, f: Findings, ctx: dict[str, str]) -> dict[str, list[Line]]:
    """Ledger lines that raise the score, grouped by the category that caps them."""
    groups: dict[str, list[Line]] = {}
    for h in f.hits:
        sig = h.signal
        line = Line(f"signal:{sig.id}", "signal", sig.category, f"signal.{sig.id}", sig.weight, spans=h.spans)
        groups.setdefault(sig.category, []).append(line)
    url_found = [(x.rule, x.params, r.view_start, r.view_end) for r in f.reports for x in r.findings]
    email_found = [(x.rule, x.params, x.view_start, x.view_end) for x in f.email_found]
    for kind, rules, found in (
        ("url", kb.url_rules, url_found),
        ("email", kb.email_rules, email_found),
    ):
        lines = _rule_lines(kind, rules.category, cast("Mapping[str, float]", rules.rules), found)
        if lines:
            groups[rules.category] = lines
    if f.flags:
        spans = [(x.view_start, x.view_end) for x in f.flags]
        groups["guard"] = [Line("guard", "guard", "guard", "guard.label", kb.guard.weight, spans=spans)]
    raising = [m for m in kb.context.modifiers if ctx[m.field] == m.value and m.weight > 0]
    if raising:
        groups["context"] = [
            Line(f"context:{m.id}", "context", "context", f"context.{m.id}", m.weight) for m in raising
        ]
    return groups


def _counter_lines(kb: Knowledge, f: Findings, ctx: dict[str, str]) -> list[Line]:
    """Ledger lines that lower the score: reassuring context answers and counter-evidence."""
    lowering = [m for m in kb.context.modifiers if ctx[m.field] == m.value and m.weight <= 0]
    lines = [Line(f"context:{m.id}", "context", "context", f"context.{m.id}", -m.weight) for m in lowering]
    for ch in f.counter_hits:
        rule = ch.rule
        lines.append(
            Line(
                f"counter:{rule.id}",
                "counter",
                "counter",
                f"counter.{rule.id}",
                rule.weight,
                dict(ch.params),
                list(ch.spans),
            )
        )
    return lines


# ---------------------------------------------------------------- 3. verdict


def _band_for(kb: Knowledge, score: int, risk_lines: list[Line], f: Findings, original: str) -> str:
    """The verdict band, or "insufficient" for a short message with nothing to go on."""
    ins = kb.scoring.insufficient
    too_short = count_words(original) < ins.min_words or count_letters(original) < ins.min_letters
    if not risk_lines and not f.reports and too_short:
        return "insufficient"
    return _band(kb, score)


def _uncertainty(kb: Knowledge, band: str, score: int, risk_lines: list[Line]) -> str:
    """High near a band edge or when there is little to go on; medium when one tactic carries it."""
    sc = kb.scoring
    thresholds = [b.min_score for b in sc.bands if b.min_score > 0]
    if band == "insufficient" or any(abs(score - th) <= sc.borderline_margin for th in thresholds):
        return "high"
    one_tactic = len({ln.category for ln in risk_lines}) == 1 and band != "no_strong_signs"
    quiet_but_raised = band == "no_strong_signs" and score >= sc.quiet_uncertainty_score
    return "medium" if one_tactic or quiet_but_raised else "low"


def _reason(tr: Translate, risk_lines: list[Line], counter: list[Line]) -> str:
    """One sentence naming the strongest reasons for the verdict."""
    active = [c for c in counter if not c.suppressed]
    if len(risk_lines) >= 2:
        return tr(
            "reason.two",
            {
                "a": tr(risk_lines[0].key, risk_lines[0].params),
                "b": tr(risk_lines[1].key, risk_lines[1].params),
            },
        )
    if risk_lines:
        return tr("reason.one", {"a": tr(risk_lines[0].key, risk_lines[0].params)})
    if active:
        return tr("reason.counter_only", {"a": tr(active[0].key, active[0].params)})
    return tr("reason.none", None)


# ---------------------------------------------------------------- 4. presentation


def _ledger(tr: Translate, view: View, scored: Scored) -> list[LedgerItem]:
    """The prior, then risk lines by size, then counter lines: they sum exactly to the logit."""
    order = [scored.lines[0], *sorted(scored.lines[1:], key=lambda x: -x.value), *scored.counter_lines]
    return [
        LedgerItem(
            id=ln.id,
            kind=ln.kind,
            category=ln.category,
            label=tr(ln.key, ln.params),
            weight=ln.weight,
            value=ln.value,
            suppressed=ln.suppressed,
            spans=_spans(view, ln.spans),
        )
        for ln in order
    ]


def _evidence(tr: Translate, view: View, scored: Scored) -> list[Evidence]:
    """Every highlighted span in the original text, with the reason it counted."""
    out = [
        Evidence(start=sp.start, end=sp.end, kind=ln.kind, ref=ln.id, label=tr(ln.key, ln.params))
        for ln in [*scored.lines[1:], *scored.counter_lines]
        for sp in _spans(view, ln.spans)
    ]
    return sorted(out, key=lambda e: (e.start, -e.end))


def _tactics(kb: Knowledge, tr: Translate, scored: Scored) -> list[Tactic]:
    """Signal lines grouped into manipulation tactics, strongest first."""
    out = []
    for cat in kb.categories:
        lines = [ln for ln in scored.lines if ln.kind == "signal" and ln.category == cat]
        if lines:
            out.append(
                Tactic(
                    category=cat,
                    label=tr(f"category.{cat}.label", None),
                    why=tr(f"category.{cat}.why", None),
                    signals=[tr(ln.key, ln.params) for ln in lines],
                    contribution=round(sum(ln.value for ln in lines), 3),
                )
            )
    return sorted(out, key=lambda x: -x.contribution)


def _urls_out(tr: Translate, f: Findings) -> list[UrlOut]:
    """Per-link findings with offsets in the original text."""
    out = []
    for rep in f.reports:
        s, e = f.view.span(rep.view_start, rep.view_end)
        findings = [UrlFindingOut(rule=x.rule, label=tr(f"url.{x.rule}", x.params)) for x in rep.findings]
        out.append(
            UrlOut(host=rep.host, start=s, end=e, official_brand=rep.official_brand, findings=findings)
        )
    return out


def _spans(view: View, spans: list[tuple[int, int]]) -> list[Span]:
    """Map view offsets back to the user's original text."""
    return [Span(start=s, end=e) for s, e in (view.span(a, b) for a, b in spans)]


def _analyse(kb: Knowledge, req: AnalyzeRequest, ctx: dict[str, str]) -> AnalyzeResponse:
    """Analyse without the cache: find, build the ledger, score, explain, then attach guidance."""
    original = req.text
    detected = detect_language(kb, original)
    ui = req.language if req.language != "auto" else kb.languages.ui_language_for[detected]
    tr: Translate = partial(t, kb, ui)
    f = _find(kb, original)

    groups, counter = _risk_groups(kb, f, ctx), _counter_lines(kb, f, ctx)
    scored = score_lines(kb, groups, counter, bool(f.flags), f.hard)
    risk_lines = sorted([ln for ln in scored.lines[1:] if ln.value > 0], key=lambda ln: -ln.value)
    band = _band_for(kb, scored.score, risk_lines, f, original)
    uncertainty = _uncertainty(kb, band, scored.score, risk_lines)
    if band == "insufficient":
        change = tr("change.need_more", None)
    elif band == "no_strong_signs":
        change = tr("change.would_raise", None)
    else:
        top = risk_lines[0]
        alt = score_lines(kb, groups, counter, bool(f.flags), f.hard, exclude=top.id)
        change = tr("change.without_top", {"label": tr(top.key, top.params), "score": str(alt.score)})

    verdict = Verdict(
        band=cast("BandId", band),
        label=tr(f"band.{band}", None),
        summary=tr(f"band.{band}.summary", None),
        score=scored.score,
        logit=scored.logit,
        uncertainty=cast("UncertaintyId", uncertainty),
        uncertainty_label=tr(f"uncertainty.{uncertainty}", None),
        reason=_reason(tr, risk_lines, scored.counter_lines),
        what_would_change=change,
    )
    response = AnalyzeResponse(
        verdict=verdict,
        ledger=_ledger(tr, f.view, scored),
        evidence=_evidence(tr, f.view, scored),
        tactics=_tactics(kb, tr, scored),
        entities=[
            EntityOut(kind=e.kind, masked=e.masked, start=s, end=end)
            for e in f.entities
            for s, end in (f.view.span(e.view_start, e.view_end),)
        ],
        url_findings=_urls_out(tr, f),
        email_findings=[
            UrlFindingOut(rule=x.rule, label=tr(f"email.{x.rule}", x.params)) for x in f.email_found
        ],
        counter_evidence=[
            CounterOut(
                id=c.id,
                label=tr(c.key, c.params),
                why=tr(f"{c.key}.why", None) if c.kind == "counter" else "",
                value=c.value,
                suppressed=c.suppressed,
            )
            for c in scored.counter_lines
        ],
        guard=GuardOut(
            flagged=bool(f.flags),
            rules=sorted({x.rule_id for x in f.flags}),
            label=tr("guard.why", None) if f.flags else None,
            spans=_spans(f.view, [(x.view_start, x.view_end) for x in f.flags]),
        ),
        kind=cast("KindId", req.kind if req.kind != "auto" else detect_kind(kb, f.view.text)),
        language=LanguageOut(detected=detected, ui=ui),
        context=ctx,
        engine_version=ENGINE_VERSION,
        data_version=kb.data_version,
    )
    advice.attach(kb, response, hits=f.hits, reports=f.reports, view_text=f.text, ui=ui)
    return response
