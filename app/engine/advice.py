"""Guidance built from the verdict and the user's context.

Playbook tracking, next-move forecast, the context-aware action plan, golden-hour damage control,
the ask-back verifier and the family alert text. Everything here is selected from data files using
what the engine found in the user's message and the context they gave.
"""

from __future__ import annotations

from typing import Any, cast

from app.engine import urls as urls_mod
from app.engine.extras import Extras, Playbook, Resource, RuleWhen, bundle
from app.engine.i18n import t
from app.engine.knowledge import Knowledge
from app.engine.signals import SignalHit
from app.engine.urls import UrlReport
from app.schemas import AnalyzeResponse

RISKY_BANDS = ("likely_scam", "suspicious")
CONTEXT_FIELDS = ("persona", "expecting", "known_sender", "already")


# ---------------------------------------------------------------- serialisers (also used by the API)


def resource_out(r: Resource, lang: str) -> dict[str, Any]:
    """Serialise a helpline or portal for the response."""
    return {
        "id": r.id,
        "kind": r.kind,
        "value": r.value,
        "name": r.name.get(lang),
        "description": r.description.get(lang),
        "source_url": r.source_url,
        "last_verified": r.last_verified,
    }


def playbook_out(ex: Extras, pb: Playbook, lang: str) -> dict[str, Any]:
    """Serialise a playbook with its stages and breaker in one language."""
    return {
        "id": pb.id,
        "name": pb.name.get(lang),
        "summary": pb.summary.get(lang),
        "red_flags": [f.get(lang) for f in pb.red_flags],
        "stages": [
            {
                "id": s.id,
                "title": s.title.get(lang),
                "description": s.description.get(lang),
                "next_demand": s.next_demand.get(lang),
            }
            for s in pb.stages
        ],
        "breaker": {"question": pb.breaker.question.get(lang), "why": pb.breaker.why.get(lang)},
        "safe_response": pb.safe_response.get(lang),
        "resources": [resource_out(ex.resources[r], lang) for r in pb.resources],
    }


def plan_out(ex: Extras, plan_id: str, lang: str) -> dict[str, Any]:
    """Serialise a damage-control plan with its ordered steps in one language."""
    plan = ex.plans[plan_id]
    return {
        "id": plan.id,
        "title": plan.title.get(lang),
        "time_box": plan.time_box.get(lang),
        "steps": [
            {
                "when": s.when,
                "when_label": ex.plan_labels[s.when].get(lang),
                "text": s.text.get(lang),
                "resources": [resource_out(ex.resources[r], lang) for r in s.resources],
            }
            for s in plan.steps
        ],
    }


# ---------------------------------------------------------------- playbook tracking


def _turn_starts(text: str) -> list[int]:
    starts = [0]
    for i, ch in enumerate(text):
        if ch == "\n":
            starts.append(i + 1)
    return starts


def _turn_of(starts: list[int], pos: int) -> int:
    lo, hi = 0, len(starts) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if starts[mid] <= pos:
            lo = mid
        else:
            hi = mid - 1
    return lo


def match_playbooks(ex: Extras, fired: dict[str, list[int]]) -> list[dict[str, Any]]:
    """`fired` maps a reference (signal id, url:rule, url:*) to the positions where it occurred."""
    cfg = ex.advice.playbook_match
    matches = []
    for order, pb in enumerate(ex.playbooks.values()):
        anchors = [a for a in pb.anchors if a in fired]
        stages = [i for i, st in enumerate(pb.stages) if any(s in fired for s in st.signals)]
        if not anchors and len(stages) < cfg.min_stages_without_anchor:
            continue
        raw = cfg.base + cfg.per_anchor * len(anchors) + cfg.per_stage * len(stages)
        matches.append(
            {
                "pb": pb,
                "anchors": anchors,
                "stages": stages,
                "confidence": round(min(cfg.max_confidence, raw), 2),
                "rank": (len(anchors), len(stages), -order),
            }
        )
    matches.sort(key=lambda m: cast("tuple[int, int, int]", m["rank"]), reverse=True)
    return matches


def _level(ex: Extras, conf: float) -> str:
    cfg = ex.advice.playbook_match
    return "high" if conf >= cfg.high_from else "medium" if conf >= cfg.medium_from else "low"


# ---------------------------------------------------------------- main entry


def _fired(hits: list[SignalHit], reports: list[UrlReport]) -> dict[str, list[int]]:
    """Map every signal id and URL rule (plus "url:*" for any link) to the positions where it fired."""
    fired: dict[str, list[int]] = {}
    for h in hits:
        fired.setdefault(h.signal.id, []).extend(s for s, _ in h.spans)
    for rep in reports:
        fired.setdefault("url:*", []).append(rep.view_start)
        for f in rep.findings:
            fired.setdefault(f"url:{f.rule}", []).append(rep.view_start)
    return fired


def _attach_playbook(
    ex: Extras,
    response: AnalyzeResponse,
    matches: list[dict[str, Any]],
    fired: dict[str, list[int]],
    view_text: str,
    ui: str,
) -> None:
    """Fill in the detected scam script, its stage, a per-turn timeline and the next-move forecast."""
    primary = matches[0]
    pb: Playbook = primary["pb"]
    starts = _turn_starts(view_text)
    timeline = []
    for i in primary["stages"]:
        positions = [p for s in pb.stages[i].signals for p in fired.get(s, [])]
        turn = _turn_of(starts, min(positions)) + 1 if positions else None
        timeline.append({"stage": i + 1, "turn": turn})
    current = max(primary["stages"])
    nxt = pb.stages[current + 1] if current + 1 < len(pb.stages) else None
    response.playbook = {
        **playbook_out(ex, pb, ui),
        "confidence": primary["confidence"],
        "confidence_level": _level(ex, primary["confidence"]),
        "matched_stages": [i + 1 for i in primary["stages"]],
        "current_stage": current + 1,
        "total_stages": len(pb.stages),
        "timeline": timeline if response.kind == "chat" else [],
        "alternatives": [
            {"id": m["pb"].id, "name": m["pb"].name.get(ui), "confidence": m["confidence"]}
            for m in matches[1:3]
        ],
    }
    response.forecast = {
        "current_stage": current + 1,
        "total_stages": len(pb.stages),
        "current_title": pb.stages[current].title.get(ui),
        "next_title": nxt.title.get(ui) if nxt else None,
        "next_move": pb.stages[current].next_demand.get(ui),
        "breaker_question": pb.breaker.question.get(ui),
        "breaker_why": pb.breaker.why.get(ui),
    }


def _rule_applies(
    w: RuleWhen,
    response: AnalyzeResponse,
    signal_ids: set[str],
    url_rules: set[str],
    pb: Playbook | None,
) -> bool:
    """True when every condition of an advice rule holds for this verdict, evidence and context."""
    if w.band_in and response.verdict.band not in w.band_in:
        return False
    wants_evidence = bool(w.signals_any or w.url_rules_any)
    has_evidence = bool(set(w.signals_any or ()) & signal_ids or set(w.url_rules_any or ()) & url_rules)
    if wants_evidence and not has_evidence:
        return False
    if w.playbook_in and (not pb or pb.id not in w.playbook_in):
        return False
    if w.guard is not None and w.guard != response.guard.flagged:
        return False
    return all(getattr(w, f) is None or getattr(w, f) == response.context[f] for f in CONTEXT_FIELDS)


def _action_plan(
    ex: Extras,
    response: AnalyzeResponse,
    hits: list[SignalHit],
    reports: list[UrlReport],
    pb: Playbook | None,
    ui: str,
) -> list[dict[str, str]]:
    """The playbook's safe response plus every advice rule that applies, highest priority first."""
    signal_ids = {h.signal.id for h in hits}
    url_rules = {f.rule for rep in reports for f in rep.findings}
    items: list[tuple[int, str, str]] = []
    if pb:
        items.append((ex.advice.playbook_priority, f"playbook.{pb.id}", pb.safe_response.get(ui)))
    for rule in ex.advice.rules:
        if _rule_applies(rule.when, response, signal_ids, url_rules, pb):
            items.append((rule.priority, rule.id, rule.text.get(ui)))
    items.sort(key=lambda x: (-x[0], x[1]))
    return [{"id": i, "text": txt} for _, i, txt in items[: ex.advice.max_items]]


def _verifier(
    kb: Knowledge, ex: Extras, response: AnalyzeResponse, pb: Playbook | None, view_text: str, ui: str
) -> dict[str, Any]:
    """Ask-back questions and a safe reply, naming the brand the message claims to be from."""
    mentioned = urls_mod.mentioned_brands(kb, view_text)
    brand = mentioned[0].name if mentioned else ex.advice.brand_fallback.get(ui)
    ver = pb.verifier if pb else ex.advice.verifier_default
    return {
        "questions": [q.get(ui).replace("{brand}", brand) for q in ver.questions],
        "reply": ver.reply.get(ui).replace("{brand}", brand),
        "breaker": response.forecast["breaker_question"] if response.forecast else None,
    }


def attach(
    kb: Knowledge,
    response: AnalyzeResponse,
    *,
    hits: list[SignalHit],
    reports: list[UrlReport],
    view_text: str,
    ui: str,
) -> None:
    """Fill in playbook, forecast, advice, damage control, verifier and share text on a response."""
    ex = bundle(kb)
    risky = response.verdict.band in RISKY_BANDS
    fired = _fired(hits, reports)
    matches = match_playbooks(ex, fired) if risky else []
    pb: Playbook | None = matches[0]["pb"] if matches else None
    if matches:
        _attach_playbook(ex, response, matches, fired, view_text, ui)
    response.advice = _action_plan(ex, response, hits, reports, pb, ui)
    # golden-hour damage control leads whenever something already happened
    if response.context["already"] != "nothing":
        response.damage_control = plan_out(ex, response.context["already"], ui)
    if risky:
        response.verifier = _verifier(kb, ex, response, pb, view_text, ui)
        # family alert text: the user's message is never included server-side
        name = pb.name.get(ui) if pb else response.verdict.label
        flag = pb.red_flags[0].get(ui) if pb else response.verdict.reason
        response.share_text = t(kb, ui, "share.text", {"name": name, "flag": flag})
