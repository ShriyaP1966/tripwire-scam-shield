"""Knowledge that sits on top of the risk engine.

Loads and validates scam playbooks, golden-hour damage-control plans, verified resources,
context-aware advice rules and labelled examples.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

from app.engine.knowledge import DataError, Knowledge, read_json
from app.schemas import BandId


class Strict(BaseModel):
    """Base model that rejects unknown fields, so typos in data files fail at start-up."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class LocalText(Strict):
    """Text in English with optional Hindi and Marathi versions."""

    en: str = Field(min_length=1)
    hi: str = Field(min_length=1)
    mr: str = Field(min_length=1)

    def get(self, lang: str) -> str:
        """Return the text in ``lang``, falling back to English."""
        return getattr(self, lang, None) or self.en


class Stage(Strict):
    """One stage of a scam script and the signals that reveal it."""

    id: str
    signals: list[str] = Field(min_length=1)
    title: LocalText
    description: LocalText
    next_demand: LocalText


class Breaker(Strict):
    """The question that breaks a scam script, and the safe reply."""

    question: LocalText
    why: LocalText


class Verifier(Strict):
    """Ask-back questions a real sender can answer and a scammer cannot."""

    questions: list[LocalText] = Field(min_length=3, max_length=3)
    reply: LocalText


class Playbook(Strict):
    """A scam script: its ordered stages, red flags, breaker and verifier."""

    id: str = Field(pattern=r"^[a-z_]+$")
    anchors: list[str] = Field(min_length=1)
    name: LocalText
    summary: LocalText
    red_flags: list[LocalText] = Field(min_length=1)
    stages: list[Stage] = Field(min_length=2)
    breaker: Breaker
    safe_response: LocalText
    verifier: Verifier
    resources: list[str]


class Resource(Strict):
    """A helpline or portal, with its source and last verification date."""

    id: str
    kind: Literal["phone", "url", "instruction", "info"]
    value: str
    name: LocalText
    description: LocalText
    source_url: str = Field(pattern=r"^https://")
    last_verified: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")


class PlanStep(Strict):
    """One damage-control step, time-boxed (now, within the hour, today, within 3 days)."""

    when: str
    text: LocalText
    resources: list[str] = []


class Plan(Strict):
    """A damage-control plan for something that already happened (paid, clicked, ...)."""

    id: str
    title: LocalText
    time_box: LocalText
    steps: list[PlanStep] = Field(min_length=2)


class RuleWhen(Strict):
    """Conditions under which an advice rule applies."""

    band_in: list[str] | None = None
    signals_any: list[str] | None = None
    url_rules_any: list[str] | None = None
    playbook_in: list[str] | None = None
    persona: str | None = None
    expecting: str | None = None
    known_sender: str | None = None
    already: str | None = None
    guard: bool | None = None


class AdviceRule(Strict):
    """One piece of advice and the conditions that trigger it."""

    id: str
    priority: int
    when: RuleWhen
    text: LocalText


class PlaybookMatch(Strict):
    """How sure Tripwire is that a scam script is running, from anchors and matched stages."""

    min_stages_without_anchor: int = Field(ge=1)
    base: float = Field(ge=0, le=1)
    per_anchor: float = Field(ge=0, le=1)
    per_stage: float = Field(ge=0, le=1)
    max_confidence: float = Field(gt=0, lt=1)  # never certain
    high_from: float = Field(gt=0, le=1)
    medium_from: float = Field(gt=0, le=1)


class AdviceConfig(Strict):
    """Advice rules, in display order."""

    rules: list[AdviceRule]
    playbook_priority: int
    playbook_match: PlaybookMatch
    max_items: int = Field(ge=1, le=12)
    verifier_default: Verifier
    brand_fallback: LocalText


class Example(Strict):
    """A labelled synthetic example message."""

    id: str
    label: Literal["scam", "legit"]
    kind: Literal["sms", "email", "chat", "url"]
    lang: Literal["en", "hi", "mr", "hinglish"]
    title: LocalText
    text: str = Field(min_length=1, max_length=2000)


class Examples(Strict):
    """The example messages and the note shown with them."""

    note: str
    examples: list[Example] = Field(min_length=1)


class PlanLabels(Strict):
    """Display labels for damage-control time boxes."""

    labels: dict[str, LocalText]


class Extras(Strict):
    """Everything loaded on top of the risk engine: playbooks, plans, resources, advice, examples."""

    playbooks: dict[str, Playbook]
    plans: dict[str, Plan]
    plan_labels: dict[str, LocalText]
    resources: dict[str, Resource]
    advice: AdviceConfig
    examples: Examples


def _load[T: BaseModel](cls: type[T], path: Path) -> T:

    try:
        return cls.model_validate(read_json(path))
    except ValueError as exc:
        raise DataError(f"{path.parent.name}/{path.name}: {exc}") from exc


def _need(cond: bool, msg: str) -> None:
    """Fail start-up with ``msg`` when a cross-reference between data files is broken."""
    if not cond:
        raise DataError(msg)


def _check_playbooks(
    playbooks: dict[str, Playbook], valid_refs: set[str], resources: dict[str, Resource]
) -> None:
    """Every playbook anchor and stage signal exists, and every resource it cites exists."""
    for pb in playbooks.values():
        for a in pb.anchors:
            _need(a in valid_refs, f"playbook {pb.id}: unknown anchor {a}")
        for st in pb.stages:
            for sig in st.signals:
                _need(sig in valid_refs, f"playbook {pb.id} stage {st.id}: unknown signal {sig}")
        for r in pb.resources:
            _need(r in resources, f"playbook {pb.id}: unknown resource {r}")


def _check_plans(
    kb: Knowledge, plans: dict[str, Plan], labels: dict[str, LocalText], resources: dict[str, Resource]
) -> None:
    """There is exactly one plan per "already happened" answer, with valid time labels and resources."""
    allowed_already = set(kb.context.fields["already"]) - {"nothing"}
    _need(set(plans) == allowed_already, f"plans must exist exactly for: {sorted(allowed_already)}")
    for plan in plans.values():
        for step in plan.steps:
            _need(step.when in labels, f"plan {plan.id}: unknown time label {step.when}")
            for r in step.resources:
                _need(r in resources, f"plan {plan.id}: unknown resource {r}")


def _check_advice(kb: Knowledge, advice: AdviceConfig, signal_ids: set[str], playbook_ids: set[str]) -> None:
    """Every advice condition names a real band, signal, URL rule, playbook and context answer."""
    bands = set(get_args(BandId))
    for rule in advice.rules:
        w = rule.when
        _need(not w.band_in or set(w.band_in) <= bands, f"advice {rule.id}: unknown band")
        _need(not w.signals_any or set(w.signals_any) <= signal_ids, f"advice {rule.id}: unknown signal")
        _need(
            not w.url_rules_any or set(w.url_rules_any) <= set(kb.url_rules.rules),
            f"advice {rule.id}: bad url rule",
        )
        _need(not w.playbook_in or set(w.playbook_in) <= playbook_ids, f"advice {rule.id}: unknown playbook")
        for field_name, allowed in kb.context.fields.items():
            value = getattr(w, field_name)
            _need(value is None or value in allowed, f"advice {rule.id}: bad {field_name}")


def load_into(kb: Knowledge, data_dir: Path) -> None:
    """Load, validate and cross-check the extra knowledge, and attach it to ``kb``."""
    playbooks = {
        p.id: p for p in (_load(Playbook, f) for f in sorted((data_dir / "playbooks").glob("*.json")))
    }
    plans = {p.id: p for p in (_load(Plan, f) for f in sorted((data_dir / "plans").glob("*.json")))}
    labels = _load(PlanLabels, data_dir / "plan_labels.json").labels
    res_doc = _load(_ResourceFile, data_dir / "resources.json")
    resources = {r.id: r for r in res_doc.resources}
    advice = _load(AdviceConfig, data_dir / "advice.json")
    examples = _load(Examples, data_dir / "examples" / "examples.json")

    signal_ids = {s.id for s in kb.signals}
    _check_playbooks(playbooks, signal_ids | {f"url:{r}" for r in kb.url_rules.rules} | {"url:*"}, resources)
    _check_plans(kb, plans, labels, resources)
    _check_advice(kb, advice, signal_ids, set(playbooks))
    _need(len({e.id for e in examples.examples}) == len(examples.examples), "duplicate example ids")

    kb.extras["bundle"] = Extras(
        playbooks=playbooks,
        plans=plans,
        plan_labels=labels,
        resources=resources,
        advice=advice,
        examples=examples,
    )
    kb.extras["meta_resources_last_verified"] = max(r.last_verified for r in resources.values())
    kb.extras["meta_playbooks"] = len(playbooks)
    eval_path = data_dir / "evaluation.json"
    if eval_path.exists():
        kb.extras["meta_evaluation"] = _load(Evaluation, eval_path).model_dump()


class SplitScore(Strict):
    """Precision, recall and false-alarm rate for one corpus split."""

    n: int = Field(ge=1)
    scams: int = Field(ge=0)
    legit: int = Field(ge=0)
    precision: float | None = Field(default=None, ge=0, le=1)
    recall: float | None = Field(default=None, ge=0, le=1)
    false_alarm_rate: float | None = Field(default=None, ge=0, le=1)
    accuracy: float = Field(ge=0, le=1)


class Evaluation(Strict):
    """Written by scripts/eval.py from tests/fixtures/corpus.jsonl; shown on the About tab."""

    generated: str
    engine_version: str
    data_version: str
    flagged_bands: list[str]
    heldout3: SplitScore
    heldout2: SplitScore
    heldout: SplitScore
    tuning: SplitScore
    by_language_heldout3: dict[str, SplitScore]
    by_language_heldout2: dict[str, SplitScore]
    p95_ms: float = Field(ge=0)
    p50_ms: float = Field(ge=0)
    perf_chars: int = Field(ge=1)


class _ResourceFile(Strict):
    resources: list[Resource] = Field(min_length=1)


def bundle(kb: Knowledge) -> Extras:
    """Return the extra knowledge attached to ``kb``."""
    bundle_ = kb.extras["bundle"]
    assert isinstance(bundle_, Extras)
    return bundle_
