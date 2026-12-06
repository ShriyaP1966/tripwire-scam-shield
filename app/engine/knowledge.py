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

PatternLang = Literal["en", "hi", "mr", "hinglish"]
LANGS: tuple[PatternLang, ...] = ("en", "hi", "mr", "hinglish")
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
    """Base model that rejects unknown fields, so typos in data files fail at start-up."""

    model_config = ConfigDict(extra="forbid", frozen=True)


# ---------------------------------------------------------------- pattern safety


def _check_escape(pattern: str, i: int, where: str) -> None:
    r"""Reject upper-case escapes such as \S: case folding would turn them into \s."""
    nxt = pattern[i + 1] if i + 1 < len(pattern) else ""
    if nxt.isalpha() and nxt.isupper():
        raise DataError(f"{where}: upper-case escape \\{nxt} is not allowed: {pattern!r}")


def _check_operator(pattern: str, i: int, where: str) -> None:
    """Reject '*' anywhere and '+' anywhere except directly after a whitespace class."""
    ch = pattern[i]
    if ch == "*":
        raise DataError(f"{where}: '*' is not allowed (use a bounded {{m,n}}): {pattern!r}")
    if ch == "+" and (pattern[max(0, i - 2) : i] != "\\s" or (i >= 3 and pattern[i - 3] == "\\")):
        raise DataError(f"{where}: '+' is only allowed after \\s: {pattern!r}")


def _check_bound(pattern: str, i: int, where: str) -> int:
    """Validate a {m,n} quantifier at ``i`` and return its length."""
    m = re.match(r"\{(\d+)(?:,(\d+))?\}", pattern[i:])
    if not m:
        raise DataError(f"{where}: malformed or unbounded quantifier: {pattern!r}")
    hi = int(m.group(2) or m.group(1))
    if hi > MAX_BOUND:
        raise DataError(f"{where}: quantifier bound {hi} exceeds {MAX_BOUND}: {pattern!r}")
    if i > 0 and pattern[i - 1] == ")":
        raise DataError(f"{where}: quantified groups are not allowed: {pattern!r}")
    return len(m.group(0))


def check_pattern(pattern: str, where: str) -> None:
    r"""Reject patterns that could backtrack badly (ReDoS) or that case folding would corrupt.

    Rules: no '*'; '+' only directly after '\s'; no quantifier other than '?' on a group;
    every {m,n} bounded by MAX_BOUND; no upper-case escapes (folding would change their meaning).
    """
    i, n = 0, len(pattern)
    in_class = False
    while i < n:
        ch = pattern[i]
        if ch == "\\":
            _check_escape(pattern, i, where)
            i += 2
        elif in_class:
            in_class = ch != "]"
            i += 1
        elif ch == "{":
            i += _check_bound(pattern, i, where)
        else:
            _check_operator(pattern, i, where)
            in_class = ch == "["
            i += 1
    if in_class:
        raise DataError(f"{where}: unterminated character class: {pattern!r}")


def compile_union(patterns: list[str], where: str, bounded: bool = True) -> re.Pattern[str] | None:
    """Check each pattern for ReDoS safety and compile them into one alternation."""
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

LangPatterns = dict[PatternLang, list[str]]


class SignalDef(Strict):
    """A scam signal: id, category, weight and its patterns per language."""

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
    """One signals file: a category and its signals."""

    category: str = Field(pattern=r"^[a-z_]+$")
    cap: float = Field(gt=0, le=10)
    decay: float = Field(gt=0, le=1)
    hard: bool
    signals: list[SignalDef] = Field(min_length=1)


class Band(Strict):
    """A verdict band and the score at which it starts."""

    id: Literal["likely_scam", "suspicious", "no_strong_signs"]
    min_score: int = Field(ge=0, le=100)


class Insufficient(Strict):
    """When a message is too short or empty of signals to judge."""

    min_words: int = Field(ge=1)
    min_letters: int = Field(ge=1)


class ScoringConfig(Strict):
    """Scoring settings: prior, per-category decay and caps, bands."""

    prior: float
    bands: list[Band]
    insufficient: Insufficient
    counter_cap: float = Field(ge=0)
    hard_demand_counter_cap: float = Field(ge=0)
    borderline_margin: int = Field(ge=0, le=50)
    ledger_decimals: int = Field(ge=1, le=6)
    score_floor: int = Field(ge=0, le=10)
    score_ceiling: int = Field(ge=90, le=100)
    quiet_uncertainty_score: int = Field(ge=0, le=100)  # a quiet verdict this high is "medium" certainty

    @model_validator(mode="after")
    def _bands_ordered(self) -> ScoringConfig:
        scores = [b.min_score for b in self.bands]
        if scores != sorted(scores, reverse=True) or scores[-1] != 0:
            raise ValueError("bands must be ordered by descending min_score and end at 0")
        return self


class GuardRule(Strict):
    """A guard pattern for text aimed at the checker."""

    id: str
    pattern: str


class GuardConfig(Strict):
    """Guard settings and patterns."""

    weight: float = Field(gt=0)
    rules: list[GuardRule] = Field(min_length=1)


class Negations(Strict):
    """Negation words that cancel a nearby signal ("we will never ask for your OTP")."""

    before: LangPatterns
    within: LangPatterns
    after: LangPatterns
    window_before_chars: int = Field(ge=5, le=200)
    window_after_chars: int = Field(ge=0, le=100)
    clause_breaks: str


class ContextModifier(Strict):
    """How one context answer shifts the score or the advice."""

    id: str
    field: Literal["persona", "expecting", "known_sender", "already"]
    value: str
    weight: float


class ContextConfig(Strict):
    """Context questions, their allowed answers and modifiers."""

    fields: dict[Literal["persona", "expecting", "known_sender", "already"], list[str]]
    defaults: dict[str, str]
    modifiers: list[ContextModifier]

    @model_validator(mode="after")
    def _consistent(self) -> ContextConfig:
        allowed: dict[str, list[str]] = {str(k): v for k, v in self.fields.items()}
        for name, value in self.defaults.items():
            if value not in allowed.get(name, []):
                raise ValueError(f"default {name}={value} not an allowed value")
        for m in self.modifiers:
            if m.value not in self.fields[m.field]:
                raise ValueError(f"modifier {m.id} uses unknown value {m.value}")
        return self


class LanguagesConfig(Strict):
    """Language detection settings, including the Hinglish word list."""

    devanagari_ratio: float = Field(gt=0, lt=1)
    markers: dict[Literal["hi", "mr", "hinglish"], list[str]]
    hinglish_min_markers: int = Field(ge=1)
    ui_language_for: dict[Literal["en", "hi", "mr", "hinglish"], Literal["en", "hi", "mr"]]


class UrlRules(Strict):
    """URL rule weights and thresholds."""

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
    brand_affix_min_len: int  # brand labels this long also match as a prefix or suffix (sbionline)
    known_safe_domains: list[str] = []
    group_invite_domains: list[str] = []


class Tlds(Strict):
    """Risky and common top-level domains."""

    risky: list[str]
    known: list[str]
    free_hosting: list[str]


class Brand(Strict):
    """A brand, its aliases and its official domains."""

    id: str
    name: str
    kind: str
    official_domains: list[str] = Field(min_length=1)
    aliases: list[str]


class CounterRule(Strict):
    """A counter-evidence rule: a reason a message may be genuine."""

    id: str
    type: Literal["pattern", "official_urls", "known_numbers"]
    weight: float = Field(gt=0)
    patterns: LangPatterns = {}
    numbers: list[str] = []
    requires_no_urls: bool = False
    requires_no_hard: bool = False
    requires_no_risk_categories: list[str] = []


class EntitiesConfig(Strict):
    """Entity extraction patterns and public numbers."""

    upi_handles: list[str]
    phone_pattern: str
    email_pattern: str
    upi_pattern: str
    amount_pattern: str
    remote_apps: list[str]


class EmailRules(Strict):
    """Email-header rule weights."""

    category: str
    cap: float
    decay: float
    rules: dict[
        Literal["reply_to_mismatch", "return_path_mismatch", "auth_fail", "display_name_brand_mismatch"],
        float,
    ]
    free_mail_domains: list[str]


class Manifest(Strict):
    """Data-set name and version."""

    data_version: str
    description: str


# ---------------------------------------------------------------- compiled knowledge


@dataclass(frozen=True)
class CompiledSignal:
    """A signal with its patterns compiled once at start-up."""

    id: str
    category: str
    weight: float
    hard: bool
    negatable: bool
    regex: re.Pattern[str]
    exclude: re.Pattern[str] | None


@dataclass(frozen=True)
class Category:
    """A signal category with its decay and cap."""

    id: str
    cap: float
    decay: float
    hard: bool


@dataclass(frozen=True)
class CompiledBrand:
    """A brand with its alias pattern compiled once."""

    id: str
    name: str
    official_domains: tuple[str, ...]
    labels: frozenset[str]
    alias_regex: re.Pattern[str] | None


@dataclass
class Knowledge:
    """All validated, compiled knowledge the engine reads. Built once at start-up."""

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


def read_json(path: Path) -> object:
    """Parse a JSON data file, turning any read or syntax error into a DataError."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DataError(f"{path.name}: cannot read JSON: {exc}") from exc


def _model[T: BaseModel](cls: type[T], path: Path) -> T:
    try:
        return cls.model_validate(read_json(path))
    except ValueError as exc:
        raise DataError(f"{path.relative_to(path.parents[1])}: {exc}") from exc


def _all_patterns(lp: LangPatterns) -> list[str]:
    return [p for lang in LANGS for p in lp.get(lang, [])]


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


def _load_signals(data_dir: Path) -> tuple[dict[str, Category], list[CompiledSignal]]:
    """Read every signals file: one category each, with unique signal ids."""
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
        for sig in sf.signals:
            if sig.id in seen:
                raise DataError(f"duplicate signal id {sig.id}")
            seen.add(sig.id)
            signals.append(_compile_signal(sf, sig))
    return categories, signals


def _compile_signal(sf: SignalFile, sig: SignalDef) -> CompiledSignal:
    """Compile one signal's patterns (all languages) into a single checked regex."""
    regex = compile_union(_all_patterns(sig.patterns), f"signal {sig.id}")
    if regex is None:
        raise DataError(f"signal {sig.id}: no patterns")
    return CompiledSignal(
        id=sig.id,
        category=sf.category,
        weight=sig.weight,
        hard=sf.hard,
        negatable=sig.negatable,
        regex=regex,
        exclude=compile_union(sig.exclude, f"signal {sig.id} exclude"),
    )


def _guard_rules(guard: GuardConfig) -> list[tuple[str, re.Pattern[str]]]:
    """Compile the guard patterns, matching per line."""
    out = []
    for rule in guard.rules:
        rx = compile_union([rule.pattern], f"guard {rule.id}", bounded=False)
        if rx is None:
            raise DataError(f"guard {rule.id}: empty pattern")
        out.append((rule.id, re.compile(rx.pattern, re.MULTILINE)))
    return out


def _negation_after(negations: Negations) -> re.Pattern[str] | None:
    """Negations that follow the signal ("... is not required"), anchored to a word boundary."""
    rx = compile_union(_all_patterns(negations.after), "negations.after", bounded=False)
    return re.compile(f"(?:{rx.pattern}){RIGHT}") if rx is not None else None


def _load_brands(path: Path, suffixes: frozenset[str]) -> list[CompiledBrand]:
    """Brands with their registrable labels and compiled alias pattern."""
    out = []
    for b in _model_list(Brand, path, "brands"):
        labels = frozenset(_registrable_label(d, suffixes) for d in b.official_domains)
        alias = compile_union(b.aliases, f"brand {b.id}") if b.aliases else None
        out.append(CompiledBrand(b.id, b.name, tuple(b.official_domains), labels, alias))
    return out


def _load_counter(
    path: Path, categories: dict[str, Category]
) -> tuple[list[CounterRule], dict[str, re.Pattern[str]]]:
    """Counter-evidence rules, their compiled patterns, and a check that referenced categories exist."""
    rules = _model_list(CounterRule, path, "rules")
    regex: dict[str, re.Pattern[str]] = {}
    for rule in rules:
        if rule.type == "pattern":
            rx = compile_union(_all_patterns(rule.patterns), f"counter {rule.id}")
            if rx is None:
                raise DataError(f"counter {rule.id}: pattern rule without patterns")
            regex[rule.id] = rx
        unknown = [c for c in rule.requires_no_risk_categories if c not in categories]
        if unknown:
            raise DataError(f"counter {rule.id}: unknown category {unknown[0]}")
    return rules, regex


def _strings(path: Path, key: str) -> list[str]:
    """A list of strings stored under ``key`` in a JSON object file."""
    doc = read_json(path)
    values = doc.get(key) if isinstance(doc, dict) else None
    if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
        raise DataError(f"{path.name}: expected '{key}' to be a list of strings")
    return values


def _load_i18n(i18n_dir: Path) -> dict[str, dict[str, str]]:
    """Every UI string table; each must be a flat object of strings."""
    out = {}
    for lang in UI_LANGS:
        doc = read_json(i18n_dir / f"{lang}.json")
        if not isinstance(doc, dict) or not all(isinstance(v, str) for v in doc.values()):
            raise DataError(f"i18n/{lang}.json must be a flat object of strings")
        out[lang] = {str(k): str(v) for k, v in doc.items()}
    return out


def load_knowledge(data_dir: Path, i18n_dir: Path) -> Knowledge:
    """Load every data and i18n file, validate it and compile its patterns."""
    manifest = _model(Manifest, data_dir / "manifest.json")
    scoring = _model(ScoringConfig, data_dir / "scoring.json")

    categories, signals = _load_signals(data_dir)

    guard = _model(GuardConfig, data_dir / "guard.json")
    guard_rules = _guard_rules(guard)

    negations = _model(Negations, data_dir / "negations.json")
    neg_after = _negation_after(negations)

    context = _model(ContextConfig, data_dir / "context.json")
    languages = _model(LanguagesConfig, data_dir / "languages.json")
    url_rules = _model(UrlRules, data_dir / "url_rules.json")
    tlds = _model(Tlds, data_dir / "tlds.json")
    suffixes = frozenset(_strings(data_dir / "public_suffixes.json", "multi_label"))
    shorteners = frozenset(_strings(data_dir / "shorteners.json", "domains"))
    conf = read_json(data_dir / "confusables.json")
    if not isinstance(conf, dict):
        raise DataError("confusables.json: expected an object")

    brands = _load_brands(data_dir / "brands.json", suffixes)
    counter_rules, counter_regex = _load_counter(data_dir / "counter.json", categories)

    entities = _model(EntitiesConfig, data_dir / "entities.json")
    entity_regex = {
        name: compile_union([getattr(entities, f"{name}_pattern")], f"entities.{name}", bounded=False)
        for name in ("phone", "email", "upi", "amount")
    }

    email_rules = _model(EmailRules, data_dir / "email_rules.json")
    for cat in (url_rules.category, email_rules.category):
        if cat in categories:
            raise DataError(f"category {cat} collides with a signal category")
    i18n = _load_i18n(i18n_dir)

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
    doc = read_json(path)
    if not isinstance(doc, dict) or key not in doc:
        raise DataError(f"{path.name}: expected an object with '{key}'")
    try:
        return [cls.model_validate(item) for item in doc[key]]
    except ValueError as exc:
        raise DataError(f"{path.name}: {exc}") from exc


@lru_cache(maxsize=1)
def get_knowledge() -> Knowledge:
    """Return the process-wide knowledge, loading it on first use."""
    from app.core.config import get_settings

    s = get_settings()
    return load_knowledge(s.data_dir, s.i18n_dir)
