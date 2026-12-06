"""Request and response models for the public API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Context(BaseModel):
    model_config = ConfigDict(extra="forbid")

    persona: str | None = Field(default=None, max_length=32)
    expecting: str | None = Field(default=None, max_length=32)
    known_sender: str | None = Field(default=None, max_length=32)
    already: str | None = Field(default=None, max_length=32)


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1)
    kind: Literal["auto", "sms", "email", "chat", "url"] = "auto"
    language: Literal["auto", "en", "hi", "mr"] = "auto"
    context: Context = Field(default_factory=Context)

    @field_validator("text")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("text must not be blank")
        if "\x00" in v:
            raise ValueError("text must not contain NUL characters")
        return v


class Span(BaseModel):
    start: int
    end: int


class LedgerItem(BaseModel):
    id: str
    kind: str
    category: str
    label: str
    weight: float
    value: float
    suppressed: str | None = None
    spans: list[Span] = []


class Evidence(BaseModel):
    start: int
    end: int
    kind: str
    ref: str
    label: str


class Tactic(BaseModel):
    category: str
    label: str
    why: str
    signals: list[str]
    contribution: float


class EntityOut(BaseModel):
    kind: str
    masked: str
    start: int
    end: int


class UrlFindingOut(BaseModel):
    rule: str
    label: str


class UrlOut(BaseModel):
    host: str
    start: int
    end: int
    official_brand: str | None
    findings: list[UrlFindingOut]


class CounterOut(BaseModel):
    id: str
    label: str
    why: str
    value: float
    suppressed: str | None = None


class GuardOut(BaseModel):
    flagged: bool
    rules: list[str]
    label: str | None = None
    spans: list[Span] = []


class Verdict(BaseModel):
    band: Literal["likely_scam", "suspicious", "no_strong_signs", "insufficient"]
    label: str
    summary: str
    score: int = Field(ge=0, le=100)
    logit: float
    uncertainty: Literal["low", "medium", "high"]
    uncertainty_label: str
    reason: str
    what_would_change: str


class LanguageOut(BaseModel):
    detected: Literal["en", "hi", "mr", "hinglish"]
    ui: Literal["en", "hi", "mr"]


class AnalyzeResponse(BaseModel):
    verdict: Verdict
    ledger: list[LedgerItem]
    evidence: list[Evidence]
    tactics: list[Tactic]
    entities: list[EntityOut]
    url_findings: list[UrlOut]
    email_findings: list[UrlFindingOut]
    counter_evidence: list[CounterOut]
    guard: GuardOut
    kind: Literal["sms", "email", "chat", "url"]
    language: LanguageOut
    context: dict[str, str]
    playbook: dict[str, Any] | None = None
    forecast: dict[str, Any] | None = None
    advice: list[dict[str, Any]] = []
    damage_control: dict[str, Any] | None = None
    verifier: dict[str, Any] | None = None
    share_text: str | None = None
    engine_version: str
    data_version: str
