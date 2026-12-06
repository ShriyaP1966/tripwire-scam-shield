"""Loads, validates and compiles every data file once at startup.

All scam knowledge (signals, weights, brands, lists, rules) lives in data/ and i18n/. This module holds
only the schemas and the compilation logic. Any invalid file stops the app at startup with a clear error.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.engine.normalise import fold

LANGS = ("en", "hi", "mr", "hinglish")
UI_LANGS = ("en", "hi", "mr")
MAX_BOUND = 64
# Word boundary that also understands Devanagari (the danda and double danda count as punctuation).
WORD = r"\wऀ-ॣ०-ॿ"
LEFT = rf"(?<![{WORD}])"
RIGHT = rf"(?![{WORD}])"
STATIC_KEYS = (
    "ledger.prior",
    "guard.label",
    "guard.why",
    "uncertainty.low",
    "uncertainty.medium",
    "uncertainty.high",
    "reason.two",
    "reason.one",
    "reason.counter_only",
    "reason.none",
    "change.need_more",
    "change.would_raise",
    "change.without_top",
)


class DataError(ValueError):
    """Raised when a data or i18n file is invalid."""


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# ---------------------------------------------------------------- pattern safety


def check_pattern(pattern: str, where: str) -> None:
    """Reject patterns that could backtrack badly (ReDoS) or that case folding would corrupt.

    Rules: no '*'; '+' only directly after '\\s'; no quantifier other than '?' on a group;
    every {m,n} bounded by MAX_BOUND; no upper-case escapes (folding would change their meaning).
    """
    i, n = 0, len(pattern)
    in_class = False
    while i < n:
        ch = pattern[i]
        if ch == "\\":
            nxt = pattern[i + 1] if i + 1 < n else ""
            if nxt.isalpha() and nxt.isupper():
                raise DataError(f"{where}: upper-case escape \\{nxt} is not allowed: {pattern!r}")
            i += 2
            continue
        if in_class:
            if ch == "]":
                in_class = False
            i += 1
            continue
        if ch == "[":
            in_class = True
        elif ch == "*":
            raise DataError(f"{where}: '*' is not allowed (use a bounded {{m,n}}): {pattern!r}")
        elif ch == "+":
            if pattern[max(0, i - 2) : i] != "\\s" or (i >= 3 and pattern[i - 3] == "\\"):
                raise DataError(f"{where}: '+' is only allowed after \\s: {pattern!r}")
        elif ch == "{":
            m = re.match(r"\{(\d+)(?:,(\d+))?\}", pattern[i:])
            if not m:
                raise DataError(f"{where}: malformed or unbounded quantifier: {pattern!r}")
            hi = int(m.group(2) or m.group(1))
            if hi > MAX_BOUND:
                raise DataError(f"{where}: quantifier bound {hi} exceeds {MAX_BOUND}: {pattern!r}")
            if i > 0 and pattern[i - 1] == ")":
                raise DataError(f"{where}: quantified groups are not allowed: {pattern!r}")
            i += len(m.group(0))
            continue
        i += 1
    if in_class:
        raise DataError(f"{where}: unterminated character class: {pattern!r}")


def compile_union(patterns: list[str], where: str, bounded: bool = True) -> re.Pattern[str] | None:
    if not patterns:
        return None
    parts = []
    for p in patterns:
        check_pattern(p, where)
        folded = fold(p)
        try:
            re.compile(folded)
        except re.error as exc:
            raise DataError(f"{where}: invalid regex {p!r}: {exc}") from exc
        parts.append(f"(?:{folded})")
    body = "|".join(parts)
    return re.compile(f"{LEFT}(?:{body}){RIGHT}" if bounded else body)


# ---------------------------------------------------------------- schemas

LangPatterns = dict[Literal["en", "hi", "mr", "hinglish"], list[str]]


class SignalDef(Strict):
    id: str = Field(pattern=r"^[a-z]+\.[a-z_]+$")
    weight: float = Field(gt=0, le=5)
    negatable: bool = False
    exclude: list[str] = []
    patterns: LangPatterns

    @field_validator("patterns")
    @classmethod
    def _non_empty(cls, v: LangPatterns) -> LangPatterns:
        if not v.get("en"):
            raise ValueError("every signal needs English patterns")
        return v


class SignalFile(Strict):
    category: str = Field(pattern=r"^[a-z_]+$")
    cap: float = Field(gt=0, le=10)
    decay: float = Field(gt=0, le=1)
    hard: bool
    signals: list[SignalDef] = Field(min_length=1)


class Band(Strict):
    id: Literal["likely_scam", "suspicious", "no_strong_signs"]
    min_score: int = Field(ge=0, le=100)


class Insufficient(Strict):
    min_words: int = Field(ge=1)
    min_letters: int = Field(ge=1)


class ScoringConfig(Strict):
    prior: float
    bands: list[Band]
    insufficient: Insufficient
    counter_cap: float = Field(ge=0)
    hard_demand_counter_cap: float = Field(ge=0)
    borderline_margin: int = Field(ge=0, le=50)
    ledger_decimals: int = Field(ge=1, le=6)
    score_floor: int = Field(ge=0, le=10)
    score_ceiling: int = Field(ge=90, le=100)

    @model_validator(mode="after")
    def _bands_ordered(self) -> ScoringConfig:
        scores = [b.min_score for b in self.bands]
        if scores != sorted(scores, reverse=True) or scores[-1] != 0:
            raise ValueError("bands must be ordered by descending min_score and end at 0")
        return self


class GuardRule(Strict):
    id: str
    pattern: str


class GuardConfig(Strict):
    weight: float = Field(gt=0)
    rules: list[GuardRule] = Field(min_length=1)


class Negations(Strict):
    before: LangPatterns
    within: LangPatterns
    after: LangPatterns
    window_before_chars: int = Field(ge=5, le=200)
    window_after_chars: int = Field(ge=0, le=100)
    clause_breaks: str


class ContextModifier(Strict):
    id: str
    field: Literal["persona", "expecting", "known_sender", "already"]
    value: str
    weight: float


class ContextConfig(Strict):
    fields: dict[Literal["persona", "expecting", "known_sender", "already"], list[str]]
    defaults: dict[str, str]
    modifiers: list[ContextModifier]

    @model_validator(mode="after")
    def _consistent(self) -> ContextConfig:
        for name, value in self.defaults.items():
            if value not in self.fields.get(name, []):  # type: ignore[call-overload]
                raise ValueError(f"default {name}={value} not an allowed value")
        for m in self.modifiers:
            if m.value not in self.fields[m.field]:
                raise ValueError(f"modifier {m.id} uses unknown value {m.value}")
        return self


class LanguagesConfig(Strict):
    devanagari_ratio: float = Field(gt=0, lt=1)
    markers: dict[Literal["hi", "mr", "hinglish"], list[str]]
    hinglish_min_markers: int = Field(ge=1)
    ui_language_for: dict[Literal["en", "hi", "mr", "hinglish"], Literal["en", "hi", "mr"]]


class UrlRules(Strict):
    category: str
    cap: float = Field(gt=0)
    decay: float = Field(gt=0, le=1)
    rules: dict[str, float]
    keywords: list[str]
    max_subdomains: int
    max_hyphens: int
    lookalike_min_len_d1: int
    lookalike_min_len_d2: int
    brand_token_min_len: int
    known_safe_domains: list[str] = []
    group_invite_domains: list[str] = []


class Tlds(Strict):
    risky: list[str]
    known: list[str]
    free_hosting: list[str]


class Brand(Strict):
    id: str
    name: str
    kind: str
    official_domains: list[str] = Field(min_length=1)
    aliases: list[str]


class CounterRule(Strict):
    id: str
    type: Literal["pattern", "official_urls", "known_numbers"]
    weight: float = Field(gt=0)
    patterns: LangPatterns = {}
    numbers: list[str] = []
    requires_no_urls: bool = False
    requires_no_hard: bool = False
    requires_no_risk_categories: list[str] = []


class EntitiesConfig(Strict):
    upi_handles: list[str]
    phone_pattern: str
    email_pattern: str
    upi_pattern: str
    amount_pattern: str
    remote_apps: list[str]


class EmailRules(Strict):
    category: str
    cap: float
    decay: float
    rules: dict[
        Literal["reply_to_mismatch", "return_path_mismatch", "auth_fail", "display_name_brand_mismatch"],
        float,
    ]
    free_mail_domains: list[str]


class Manifest(Strict):
    data_version: str
    description: str


# ---------------------------------------------------------------- compiled knowledge


@dataclass(frozen=True)
class CompiledSignal:
    id: str
    category: str
    weight: float
    hard: bool
    negatable: bool
    regex: re.Pattern[str]
    exclude: re.Pattern[str] | None


@dataclass(frozen=True)
class Category:
    id: str
    cap: float
    decay: float
    hard: bool


@dataclass(frozen=True)
class CompiledBrand:
    id: str
    name: str
    official_domains: tuple[str, ...]
    labels: frozenset[str]
    alias_regex: re.Pattern[str] | None


@dataclass
class Knowledge:
    manifest: Manifest
    data_version: str
    scoring: ScoringConfig
    categories: dict[str, Category]
    signals: list[CompiledSignal]
    guard: GuardConfig
    guard_rules: list[tuple[str, re.Pattern[str]]]
    negation_before: re.Pattern[str] | None
    negation_within: re.Pattern[str] | None
    negation_after: re.Pattern[str] | None
    negations: Negations
    context: ContextConfig
    languages: LanguagesConfig
    url_rules: UrlRules
    tlds: Tlds
    multi_label_suffixes: frozenset[str]
    shorteners: frozenset[str]
    confusable_chars: dict[str, str]
    confusable_sequences: dict[str, str]
    brands: list[CompiledBrand]
    counter_rules: list[CounterRule]
    counter_regex: dict[str, re.Pattern[str]]
    entities: EntitiesConfig
    entity_regex: dict[str, re.Pattern[str]]
    email_rules: EmailRules
    i18n: dict[str, dict[str, str]]
    extras: dict[str, object] = field(default_factory=dict)

    def label_keys(self) -> set[str]:
        """Every i18n key the engine can emit, used by validation and the i18n test."""
        keys = {f"signal.{s.id}" for s in self.signals}
        keys |= {f"category.{c}.label" for c in self.categories} | {
            f"category.{c}.why" for c in self.categories
        }
        keys |= {f"url.{r}" for r in self.url_rules.rules}
        keys |= {f"email.{r}" for r in self.email_rules.rules}
        keys |= {f"counter.{r.id}" for r in self.counter_rules} | {
            f"counter.{r.id}.why" for r in self.counter_rules
        }
        keys |= {f"context.{m.id}" for m in self.context.modifiers}
        keys |= {f"guard.{r.id}" for r in self.guard.rules}
        bands = [*(b.id for b in self.scoring.bands), "insufficient"]
        keys |= {f"band.{b}" for b in bands} | {f"band.{b}.summary" for b in bands}
        keys |= set(STATIC_KEYS)
        return keys


def _read(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DataError(f"{path.name}: cannot read JSON: {exc}") from exc


def _model[T: BaseModel](cls: type[T], path: Path) -> T:
    try:
        return cls.model_validate(_read(path))
    except ValueError as exc:
        raise DataError(f"{path.relative_to(path.parents[1])}: {exc}") from exc


def _all_patterns(lp: LangPatterns) -> list[str]:
    return [p for lang in LANGS for p in lp.get(lang, [])]  # type: ignore[call-overload]


def _registrable_label(domain: str, suffixes: frozenset[str]) -> str:
    labels = domain.split(".")
    for k in range(len(labels) - 1, 0, -1):
        if ".".join(labels[-k:]) in suffixes and len(labels) > k:
            return labels[-k - 1]
    return labels[-2] if len(labels) >= 2 else labels[0]


def _hash_files(paths: list[Path]) -> str:
    h = hashlib.sha256()
    # Line endings are normalised so a Windows checkout (CRLF) and Linux (LF) give the same version.
    for p in sorted(paths, key=lambda q: q.as_posix()):
        h.update(p.name.encode())
        h.update(p.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:10]


def load_knowledge(data_dir: Path, i18n_dir: Path) -> Knowledge:
    manifest = _model(Manifest, data_dir / "manifest.json")
    scoring = _model(ScoringConfig, data_dir / "scoring.json")

    categories: dict[str, Category] = {}
    signals: list[CompiledSignal] = []
    seen: set[str] = set()
    signal_files = sorted((data_dir / "signals").glob("*.json"))
    if not signal_files:
        raise DataError("data/signals has no files")
    for path in signal_files:
        sf = _model(SignalFile, path)
        if sf.category in categories:
            raise DataError(f"duplicate category {sf.category}")
        categories[sf.category] = Category(sf.category, sf.cap, sf.decay, sf.hard)
        for s in sf.signals:
            if s.id in seen:
                raise DataError(f"duplicate signal id {s.id}")
            seen.add(s.id)
            regex = compile_union(_all_patterns(s.patterns), f"signal {s.id}")
            assert regex is not None
            signals.append(
                CompiledSignal(
                    id=s.id,
                    category=sf.category,
                    weight=s.weight,
                    hard=sf.hard,
                    negatable=s.negatable,
                    regex=regex,
                    exclude=compile_union(s.exclude, f"signal {s.id} exclude"),
                )
            )

    guard = _model(GuardConfig, data_dir / "guard.json")
    guard_rules = []
    for r in guard.rules:
        rx = compile_union([r.pattern], f"guard {r.id}", bounded=False)
        assert rx is not None
        guard_rules.append((r.id, re.compile(rx.pattern, re.MULTILINE)))

    negations = _model(Negations, data_dir / "negations.json")
    after_parts = _all_patterns(negations.after)
    neg_after = compile_union(after_parts, "negations.after", bounded=False)
    if neg_after is not None:
        neg_after = re.compile(f"(?:{neg_after.pattern}){RIGHT}")

    context = _model(ContextConfig, data_dir / "context.json")
    languages = _model(LanguagesConfig, data_dir / "languages.json")
    url_rules = _model(UrlRules, data_dir / "url_rules.json")
    tlds = _model(Tlds, data_dir / "tlds.json")
    suffixes = frozenset(_read(data_dir / "public_suffixes.json")["multi_label"])  # type: ignore[index]
    shorteners = frozenset(_read(data_dir / "shorteners.json")["domains"])  # type: ignore[index]
    conf = _read(data_dir / "confusables.json")
    assert isinstance(conf, dict)

    brands: list[CompiledBrand] = []
    for b in _model_list(Brand, data_dir / "brands.json", "brands"):
        labels = frozenset(_registrable_label(d, suffixes) for d in b.official_domains)
        alias = compile_union(b.aliases, f"brand {b.id}") if b.aliases else None
        brands.append(CompiledBrand(b.id, b.name, tuple(b.official_domains), labels, alias))

    counter_doc = _read(data_dir / "counter.json")
    assert isinstance(counter_doc, dict)
    try:
        counter_rules = [CounterRule.model_validate(r) for r in counter_doc["rules"]]
    except (KeyError, ValueError) as exc:
        raise DataError(f"counter.json: {exc}") from exc
    counter_regex = {}
    for r in counter_rules:
        if r.type == "pattern":
            rx = compile_union(_all_patterns(r.patterns), f"counter {r.id}")
            if rx is None:
                raise DataError(f"counter {r.id}: pattern rule without patterns")
            counter_regex[r.id] = rx
        for cat in r.requires_no_risk_categories:
            if cat not in categories:
                raise DataError(f"counter {r.id}: unknown category {cat}")

    entities = _model(EntitiesConfig, data_dir / "entities.json")
    entity_regex = {
        name: compile_union([getattr(entities, f"{name}_pattern")], f"entities.{name}", bounded=False)
        for name in ("phone", "email", "upi", "amount")
    }

    email_rules = _model(EmailRules, data_dir / "email_rules.json")
    for cat in (url_rules.category, email_rules.category):
        if cat in categories:
            raise DataError(f"category {cat} collides with a signal category")

    i18n = {}
    for lang in UI_LANGS:
        doc = _read(i18n_dir / f"{lang}.json")
        if not isinstance(doc, dict) or not all(isinstance(v, str) for v in doc.values()):
            raise DataError(f"i18n/{lang}.json must be a flat object of strings")
        i18n[lang] = doc

    # evaluation.json describes the data rather than being part of it, so it is left out of the hash.
    knowledge_files = [p for p in data_dir.rglob("*.json") if p.name != "evaluation.json"]
    all_files = knowledge_files + list(i18n_dir.glob("*.json"))
    kb = Knowledge(
        manifest=manifest,
        data_version=f"{manifest.data_version}+{_hash_files(all_files)}",
        scoring=scoring,
        categories=categories,
        signals=signals,
        guard=guard,
        guard_rules=guard_rules,
        negation_before=compile_union(_all_patterns(negations.before), "negations.before"),
        negation_within=compile_union(_all_patterns(negations.within), "negations.within"),
        negation_after=neg_after,
        negations=negations,
        context=context,
        languages=languages,
        url_rules=url_rules,
        tlds=tlds,
        multi_label_suffixes=suffixes,
        shorteners=shorteners,
        confusable_chars=dict(conf["chars"]),
        confusable_sequences=dict(conf["sequences"]),
        brands=brands,
        counter_rules=counter_rules,
        counter_regex=counter_regex,
        entities=entities,
        entity_regex={k: v for k, v in entity_regex.items() if v is not None},
        email_rules=email_rules,
        i18n=i18n,
    )

    from app.engine import extras  # late import: playbooks, plans, resources, examples

    extras.load_into(kb, data_dir)

    missing = sorted(k for k in kb.label_keys() if k not in i18n["en"])
    if missing:
        raise DataError(f"i18n/en.json is missing keys: {', '.join(missing[:20])}")
    return kb


def _model_list[T: BaseModel](cls: type[T], path: Path, key: str) -> list[T]:
    doc = _read(path)
    if not isinstance(doc, dict) or key not in doc:
        raise DataError(f"{path.name}: expected an object with '{key}'")
    try:
        return [cls.model_validate(item) for item in doc[key]]
    except ValueError as exc:
        raise DataError(f"{path.name}: {exc}") from exc


@lru_cache(maxsize=1)
def get_knowledge() -> Knowledge:
    from app.core.config import get_settings

    s = get_settings()
    return load_knowledge(s.data_dir, s.i18n_dir)
