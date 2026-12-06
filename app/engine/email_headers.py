"""Checks on pasted email headers (From / Reply-To / Return-Path / Authentication-Results)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.engine.knowledge import Knowledge
from app.engine.urls import is_under, registrable

HEADER = re.compile(
    r"^(from|reply-to|return-path|authentication-results|sender)\s{0,3}:\s{0,3}(.{0,500})$", re.MULTILINE
)
ADDRESS = re.compile(r"[a-z0-9._%+-]{1,64}@([a-z0-9-]{1,63}(?:\.[a-z0-9-]{1,63}){1,4})")
AUTH_FAIL = re.compile(r"\b(?:spf|dkim|dmarc)\s{0,2}=\s{0,2}(?:fail|softfail|permerror)\b")


@dataclass
class EmailFinding:
    """One email-header problem, with the header line's position in the view."""

    rule: str
    view_start: int
    view_end: int
    params: dict[str, str] = field(default_factory=dict)


def _domain(value: str) -> str | None:
    m = ADDRESS.search(value)
    return m.group(1) if m else None


Header = tuple[str, int, int]  # value, start, end
PAIRED = (("reply-to", "reply_to_mismatch"), ("return-path", "return_path_mismatch"))


def _display_brand(kb: Knowledge, from_header: Header, from_domain: str) -> EmailFinding | None:
    """A sender name that claims a brand ("HDFC Bank") on a domain the brand does not own."""
    value, start, end = from_header
    display = value.split("<", 1)[0]
    brand = next((b for b in kb.brands if b.alias_regex and b.alias_regex.search(display)), None)
    if brand is None or any(is_under(from_domain, d) for d in brand.official_domains):
        return None
    return EmailFinding(
        "display_name_brand_mismatch", start, end, {"brand": brand.name, "domain": from_domain}
    )


def _paired_domains(kb: Knowledge, headers: dict[str, Header], from_domain: str) -> list[EmailFinding]:
    """Reply-To or Return-Path on a different organisation's domain than From."""
    out = []
    for key, rule in PAIRED:
        if key not in headers:
            continue
        value, start, end = headers[key]
        other = _domain(value)
        if other and registrable(kb, other) != registrable(kb, from_domain):
            out.append(EmailFinding(rule, start, end, {"domain": other, "from": from_domain}))
    return out


def analyse(kb: Knowledge, text: str) -> list[EmailFinding]:
    """Check pasted From, Reply-To, Return-Path and Authentication-Results headers."""
    headers: dict[str, Header] = {}
    for m in HEADER.finditer(text):
        headers.setdefault(m.group(1), (m.group(2), m.start(), m.end()))
    if "from" not in headers:
        return []
    out: list[EmailFinding] = []
    from_domain = _domain(headers["from"][0])
    if from_domain:
        display = _display_brand(kb, headers["from"], from_domain)
        out += [display] if display else []
        out += _paired_domains(kb, headers, from_domain)
    auth = headers.get("authentication-results")
    if auth and AUTH_FAIL.search(auth[0]):
        out.append(EmailFinding("auth_fail", auth[1], auth[2]))
    return out
