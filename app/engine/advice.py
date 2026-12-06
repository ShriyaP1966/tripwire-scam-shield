"""Playbook tracking, next-move forecast, the context-aware action plan, golden-hour damage control,
the ask-back verifier and the family alert text. Everything here is selected from data files using
what the engine found in the user's message and the context they gave."""

from __future__ import annotations

from typing import Any

from app.engine import urls as urls_mod
from app.engine.entities import Entity
from app.engine.extras import Extras, Playbook, Resource, bundle
from app.engine.i18n import t
from app.engine.knowledge import Knowledge
from app.engine.signals import SignalHit
from app.engine.urls import UrlReport
from app.schemas import AnalyzeResponse

RISKY_BANDS = ("likely_scam", "suspicious")


# ---------------------------------------------------------------- serialisers (also used by the API)


def resource_out(r: Resource, lang: str) -> dict[str, Any]:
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
    matches = []
    for order, pb in enumerate(ex.playbooks.values()):
        anchors = [a for a in pb.anchors if a in fired]
        stages = [i for i, st in enumerate(pb.stages) if any(s in fired for s in st.signals)]
        if not anchors and len(stages) < 2:
            continue
        confidence = min(0.95, 0.35 + 0.2 * len(anchors) + 0.15 * len(stages))
        matches.append(
            {
                "pb": pb,
                "anchors": anchors,
                "stages": stages,
                "confidence": round(confidence, 2),
                "rank": (len(anchors), len(stages), -order),
            }
        )
    matches.sort(key=lambda m: m["rank"], reverse=True)
    return matches


def _level(conf: float) -> str:
    return "high" if conf >= 0.75 else "medium" if conf >= 0.5 else "low"


# ---------------------------------------------------------------- main entry


def attach(
    kb: Knowledge,
    response: AnalyzeResponse,
    *,
    hits: list[SignalHit],
    reports: list[UrlReport],
    entities: list[Entity],
    view_text: str,
    ui: str,
) -> None:
    ex = bundle(kb)
    band = response.verdict.band
    ctx = response.context

    fired: dict[str, list[int]] = {}
    for h in hits:
        fired.setdefault(h.signal.id, []).extend(s for s, _ in h.spans)
    for rep in reports:
        fired.setdefault("url:*", []).append(rep.view_start)
        for f in rep.findings:
            fired.setdefault(f"url:{f.rule}", []).append(rep.view_start)

    matches = match_playbooks(ex, fired) if band in RISKY_BANDS else []
    primary = matches[0] if matches else None
    pb = primary["pb"] if primary else None

    if primary and pb:
        starts = _turn_starts(view_text)
        timeline = []
        for i in primary["stages"]:
            positions = [p for s in pb.stages[i].signals for p in fired.get(s, [])]
            timeline.append(
                {"stage": i + 1, "turn": _turn_of(starts, min(positions)) + 1 if positions else None}
            )
        current = max(primary["stages"])
        nxt = pb.stages[current + 1] if current + 1 < len(pb.stages) else None
        response.playbook = {
            **playbook_out(ex, pb, ui),
            "confidence": primary["confidence"],
            "confidence_level": _level(primary["confidence"]),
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

    # action plan
    signal_ids = {h.signal.id for h in hits}
    url_rules = {f.rule for rep in reports for f in rep.findings}
    items: list[tuple[int, str, str]] = []
    if pb:
        items.append((99, f"playbook.{pb.id}", pb.safe_response.get(ui)))
    for rule in ex.advice.rules:
        w = rule.when
        if w.band_in and band not in w.band_in:
            continue
        wants_evidence = bool(w.signals_any or w.url_rules_any)
        has_evidence = bool(set(w.signals_any or ()) & signal_ids or set(w.url_rules_any or ()) & url_rules)
        if wants_evidence and not has_evidence:
            continue
        if w.playbook_in and (not pb or pb.id not in w.playbook_in):
            continue
        if w.guard is not None and w.guard != response.guard.flagged:
            continue
        if any(
            getattr(w, f) is not None and getattr(w, f) != ctx[f]
            for f in ("persona", "expecting", "known_sender", "already")
        ):
            continue
        items.append((rule.priority, rule.id, rule.text.get(ui)))
    items.sort(key=lambda x: (-x[0], x[1]))
    response.advice = [{"id": i, "text": txt} for _, i, txt in items[: ex.advice.max_items]]

    # golden-hour damage control leads whenever something already happened
    if ctx["already"] != "nothing":
        response.damage_control = plan_out(ex, ctx["already"], ui)

    # ask-back verifier
    if band in RISKY_BANDS:
        mentioned = urls_mod.mentioned_brands(kb, view_text)
        brand = mentioned[0].name if mentioned else ex.advice.brand_fallback.get(ui)
        ver = pb.verifier if pb else ex.advice.verifier_default
        response.verifier = {
            "questions": [q.get(ui).replace("{brand}", brand) for q in ver.questions],
            "reply": ver.reply.get(ui).replace("{brand}", brand),
            "breaker": response.forecast["breaker_question"] if response.forecast else None,
        }

    # family alert text (the user's message is never included server-side)
    if band in RISKY_BANDS:
        name = pb.name.get(ui) if pb else response.verdict.label
        flag = pb.red_flags[0].get(ui) if pb else response.verdict.reason
        response.share_text = t(kb, ui, "share.text", {"name": name, "flag": flag})
