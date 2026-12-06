"""Loads and validates the knowledge that sits on top of the risk engine: scam playbooks, golden-hour
damage-control plans, verified resources, context-aware advice rules and labelled examples."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

if TYPE_CHECKING:
    from app.engine.knowledge import Knowledge


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class LocalText(Strict):
    en: str = Field(min_length=1)
    hi: str = Field(min_length=1)
    mr: str = Field(min_length=1)

    def get(self, lang: str) -> str:
        return getattr(self, lang, None) or self.en


class Stage(Strict):
    id: str
    signals: list[str] = Field(min_length=1)
    title: LocalText
    description: LocalText
    next_demand: LocalText


class Breaker(Strict):
    question: LocalText
    why: LocalText


class Verifier(Strict):
    questions: list[LocalText] = Field(min_length=3, max_length=3)
    reply: LocalText


class Playbook(Strict):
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
    id: str
    kind: Literal["phone", "url", "instruction", "info"]
    value: str
    name: LocalText
    description: LocalText
    source_url: str = Field(pattern=r"^https://")
    last_verified: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")


class PlanStep(Strict):
    when: str
    text: LocalText
    resources: list[str] = []


class Plan(Strict):
    id: str
    title: LocalText
    time_box: LocalText
    steps: list[PlanStep] = Field(min_length=2)


class RuleWhen(Strict):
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
    id: str
    priority: int
    when: RuleWhen
    text: LocalText


class AdviceConfig(Strict):
    rules: list[AdviceRule]
    max_items: int = Field(ge=1, le=12)
    verifier_default: Verifier
    brand_fallback: LocalText


class Example(Strict):
    id: str
    label: Literal["scam", "legit"]
    kind: Literal["sms", "email", "chat", "url"]
    lang: Literal["en", "hi", "mr", "hinglish"]
    title: LocalText
    text: str = Field(min_length=1, max_length=2000)


class Examples(Strict):
    note: str
    examples: list[Example] = Field(min_length=1)


class PlanLabels(Strict):
    labels: dict[str, LocalText]


class Extras(Strict):
    playbooks: dict[str, Playbook]
    plans: dict[str, Plan]
    plan_labels: dict[str, LocalText]
    resources: dict[str, Resource]
    advice: AdviceConfig
    examples: Examples


def _load[T: BaseModel](cls: type[T], path: Path) -> T:
    from app.engine.knowledge import DataError, _read

    try:
        return cls.model_validate(_read(path))
    except ValueError as exc:
        raise DataError(f"{path.parent.name}/{path.name}: {exc}") from exc


def load_into(kb: Knowledge, data_dir: Path) -> None:
    from app.engine.knowledge import DataError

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
    url_refs = {f"url:{r}" for r in kb.url_rules.rules} | {"url:*"}
    valid_refs = signal_ids | url_refs

    def need(cond: bool, msg: str) -> None:
        if not cond:
            raise DataError(msg)

    for pb in playbooks.values():
        for a in pb.anchors:
            need(a in valid_refs, f"playbook {pb.id}: unknown anchor {a}")
        for st in pb.stages:
            for s in st.signals:
                need(s in valid_refs, f"playbook {pb.id} stage {st.id}: unknown signal {s}")
        for r in pb.resources:
            need(r in resources, f"playbook {pb.id}: unknown resource {r}")
    allowed_already = set(kb.context.fields["already"]) - {"nothing"}
    need(set(plans) == allowed_already, f"plans must exist exactly for: {sorted(allowed_already)}")
    for plan in plans.values():
        for step in plan.steps:
            need(step.when in labels, f"plan {plan.id}: unknown time label {step.when}")
            for r in step.resources:
                need(r in resources, f"plan {plan.id}: unknown resource {r}")
    bands = {"likely_scam", "suspicious", "no_strong_signs", "insufficient"}
    for rule in advice.rules:
        w = rule.when
        need(not w.band_in or set(w.band_in) <= bands, f"advice {rule.id}: unknown band")
        need(not w.signals_any or set(w.signals_any) <= signal_ids, f"advice {rule.id}: unknown signal")
        need(
            not w.url_rules_any or set(w.url_rules_any) <= set(kb.url_rules.rules),
            f"advice {rule.id}: bad url rule",
        )
        need(not w.playbook_in or set(w.playbook_in) <= set(playbooks), f"advice {rule.id}: unknown playbook")
        for field in ("persona", "expecting", "known_sender", "already"):
            value = getattr(w, field)
            need(value is None or value in kb.context.fields[field], f"advice {rule.id}: bad {field}")  # type: ignore[index]
    need(len({e.id for e in examples.examples}) == len(examples.examples), "duplicate example ids")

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
    heldout2: SplitScore
    heldout: SplitScore
    tuning: SplitScore
    by_language_heldout2: dict[str, SplitScore]
    p95_ms: float = Field(ge=0)
    p50_ms: float = Field(ge=0)
    perf_chars: int = Field(ge=1)


class _ResourceFile(Strict):
    resources: list[Resource] = Field(min_length=1)


def bundle(kb: Knowledge) -> Extras:
    return kb.extras["bundle"]  # type: ignore[return-value]
