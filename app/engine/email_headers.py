"""Checks on pasted email headers (From / Reply-To / Return-Path / Authentication-Results)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.engine.knowledge import Knowledge

HEADER = re.compile(
    r"^(from|reply-to|return-path|authentication-results|sender)\s{0,3}:\s{0,3}(.{0,500})$", re.MULTILINE
)
ADDRESS = re.compile(r"[a-z0-9._%+-]{1,64}@([a-z0-9-]{1,63}(?:\.[a-z0-9-]{1,63}){1,4})")
AUTH_FAIL = re.compile(r"\b(?:spf|dkim|dmarc)\s{0,2}=\s{0,2}(?:fail|softfail|permerror)\b")


@dataclass
class EmailFinding:
    rule: str
    view_start: int
    view_end: int
    params: dict[str, str] = field(default_factory=dict)


def _domain(value: str) -> str | None:
    m = ADDRESS.search(value)
    return m.group(1) if m else None


def _base(kb: Knowledge, domain: str) -> str:
    from app.engine.urls import registrable

    return registrable(kb, domain)


def analyse(kb: Knowledge, text: str) -> list[EmailFinding]:
    headers: dict[str, tuple[str, int, int]] = {}
    for m in HEADER.finditer(text):
        headers.setdefault(m.group(1), (m.group(2), m.start(), m.end()))
    if "from" not in headers:
        return []
    out: list[EmailFinding] = []
    from_value, fs, fe = headers["from"]
    from_domain = _domain(from_value)

    if from_domain:
        display = from_value.split("<", 1)[0]
        for b in kb.brands:
            if b.alias_regex and b.alias_regex.search(display):
                if not any(from_domain == d or from_domain.endswith("." + d) for d in b.official_domains):
                    out.append(
                        EmailFinding(
                            "display_name_brand_mismatch", fs, fe, {"brand": b.name, "domain": from_domain}
                        )
                    )
                break

    for key, rule in (("reply-to", "reply_to_mismatch"), ("return-path", "return_path_mismatch")):
        if key in headers and from_domain:
            other = _domain(headers[key][0])
            if other and _base(kb, other) != _base(kb, from_domain):
                _, s, e = headers[key]
                out.append(EmailFinding(rule, s, e, {"domain": other, "from": from_domain}))

    if "authentication-results" in headers:
        value, s, e = headers["authentication-results"]
        if AUTH_FAIL.search(value):
            out.append(EmailFinding("auth_fail", s, e))
    return out
