"""Static URL analyser. URLs are never fetched (no SSRF, no tipping off the scammer)."""

from __future__ import annotations

import contextlib
import ipaddress
import re
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlsplit

from app.engine.knowledge import CompiledBrand, Knowledge
from app.engine.redact import mask_handle

# URL grammar (parsing logic, not scam knowledge): explicit schemes, www., or bare host.tld[/path].
SCHEMED = re.compile(
    r"(?:https?|hxxps?|ftp)://[^\s<>\"'`]{1,2000}|upi://[^\s<>\"'`]{1,1000}|www\.[^\s<>\"'`]{1,2000}"
)
BARE = re.compile(
    r"(?<![@\w.\-/])(?:[a-z0-9¡-￿](?:[a-z0-9¡-￿-]{0,61}[a-z0-9¡-￿])?\.){1,8}"
    r"(?:[a-z¡-￿]{2,24}|xn--[a-z0-9-]{1,59})(?::\d{1,5})?(?:/[^\s<>\"'`]{0,1000})?"
)
TRAILING = ".,;:!?)]}'\"।"
LATIN = re.compile(r"[a-z]")
NON_LATIN_LETTER = re.compile(r"[^\x00-\x7f]")


@dataclass
class UrlFinding:
    rule: str
    params: dict[str, str] = field(default_factory=dict)


@dataclass
class UrlReport:
    raw: str
    host: str
    view_start: int
    view_end: int
    scheme: str
    registrable: str
    official_brand: str | None = None
    findings: list[UrlFinding] = field(default_factory=list)

    @property
    def risky(self) -> bool:
        return bool(self.findings)


def osa_distance(a: str, b: str, limit: int = 3) -> int:
    """Optimal string alignment distance (Damerau-Levenshtein with adjacent transpositions)."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev2: list[int] = []
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        prev2, prev = prev, cur
    return prev[-1]


def skeleton(kb: Knowledge, label: str) -> str:
    s = "".join(kb.confusable_chars.get(ch, ch) for ch in label)
    for seq, rep in kb.confusable_sequences.items():
        s = s.replace(seq, rep)
    return s


def registrable(kb: Knowledge, host: str) -> str:
    labels = host.split(".")
    for k in range(len(labels) - 1, 0, -1):
        if ".".join(labels[-k:]) in kb.multi_label_suffixes and len(labels) > k:
            return ".".join(labels[-k - 1 :])
    return ".".join(labels[-2:]) if len(labels) >= 2 else host


def _is_under(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


def official_brand(kb: Knowledge, host: str) -> CompiledBrand | None:
    for b in kb.brands:
        if any(_is_under(host, d) for d in b.official_domains):
            return b
    return None


def _decode_host(host: str) -> str:
    out = []
    for label in host.split("."):
        if label.startswith("xn--"):
            with contextlib.suppress(UnicodeError, ValueError):
                label = label[4:].encode("ascii").decode("punycode")
        out.append(label)
    return ".".join(out)


def _ip_host(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return host.isdigit() and len(host) >= 8  # decimal-encoded IPv4 such as 3232235777


def extract_urls(kb: Knowledge, text: str) -> list[tuple[str, int, int]]:
    found: list[tuple[str, int, int]] = []
    taken: list[tuple[int, int]] = []
    tlds = set(kb.tlds.known) | set(kb.tlds.risky)
    for rx, bare in ((SCHEMED, False), (BARE, True)):
        for m in rx.finditer(text):
            s, e = m.span()
            raw = m.group(0)
            while raw and raw[-1] in TRAILING:
                raw, e = raw[:-1], e - 1
            if not raw or any(s < te and ts < e for ts, te in taken):
                continue
            if bare and text[e : e + 1] == "@":  # local part of an email address, not a host
                continue
            if bare:
                host = raw.split("/", 1)[0].split(":", 1)[0]
                tld = host.rsplit(".", 1)[-1]
                if not (tld in tlds or tld.startswith("xn--")):
                    continue
            found.append((raw, s, e))
            taken.append((s, e))
    return sorted(found, key=lambda x: x[1])


def analyse_url(kb: Knowledge, raw: str, start: int, end: int, mentioned: list[CompiledBrand]) -> UrlReport:
    rules = kb.url_rules
    candidate = raw.replace("hxxp", "http", 1)
    if candidate.startswith("upi://"):
        return _analyse_upi(raw, start, end)
    if "://" not in candidate:
        candidate = "http://" + candidate
        scheme = ""
    else:
        scheme = candidate.split("://", 1)[0]
    try:
        parts = urlsplit(candidate)
        host = (parts.hostname or "").rstrip(".")
        port = parts.port
    except ValueError:
        parts, host, port = None, "", None
    report = UrlReport(raw, host, start, end, scheme, registrable(kb, host) if host else "")
    add = report.findings.append
    if not host:
        return report

    netloc = parts.netloc if parts else ""
    if "@" in netloc:
        add(UrlFinding("userinfo", {"host": host}))
    if _ip_host(host):
        add(UrlFinding("ip_host", {"host": host}))
        return report
    if port and port not in (80, 443):
        add(UrlFinding("nonstandard_port", {"host": host, "port": str(port)}))
    if scheme == "http":
        add(UrlFinding("plain_http", {"host": host}))
    path = (parts.path if parts else "").lower()
    if path.endswith(".apk"):
        add(UrlFinding("apk_link", {"host": host}))

    reg = report.registrable
    if host in kb.shorteners or reg in kb.shorteners:
        add(UrlFinding("shortener", {"host": host}))
        _text_brand_mismatch(report, mentioned)
        return report

    if any(_is_under(host, d) for d in rules.group_invite_domains):
        add(UrlFinding("group_invite", {"host": host}))
        return report

    brand = official_brand(kb, host)
    if brand:
        report.official_brand = brand.name
        return report
    if any(_is_under(host, d) for d in rules.known_safe_domains):
        return report

    decoded = _decode_host(host)
    if "xn--" in host:
        add(UrlFinding("punycode", {"host": decoded}))
    for label in decoded.split("."):
        if NON_LATIN_LETTER.search(label) and LATIN.search(label):
            add(UrlFinding("mixed_script", {"host": decoded}))
            break

    reg_label = registrable(kb, decoded).split(".")[0]
    suffix_labels = len(reg.split(".")) - 1
    host_labels = decoded.split(".")
    tokens = [
        t
        for label in host_labels[: len(host_labels) - suffix_labels]
        for t in re.split(r"[-_.\d]", label)
        if t
    ]

    hit_brand = None
    skel = skeleton(kb, reg_label)
    for b in kb.brands:
        for bl in b.labels:
            if len(bl) < rules.brand_token_min_len:
                continue
            if reg_label != bl and skel == bl and (NON_LATIN_LETTER.search(reg_label) or "xn--" in host):
                add(UrlFinding("homograph", {"host": decoded, "brand": b.name}))
                hit_brand = b
                break
            if reg_label != bl and skel == bl:
                add(UrlFinding("lookalike", {"host": decoded, "brand": b.name}))
                hit_brand = b
                break
            d = osa_distance(reg_label, bl, 2)
            if reg_label != bl and (
                (d == 1 and len(bl) >= rules.lookalike_min_len_d1)
                or (d == 2 and len(bl) >= rules.lookalike_min_len_d2)
            ):
                add(UrlFinding("lookalike", {"host": decoded, "brand": b.name}))
                hit_brand = b
                break
            long_enough = len(bl) >= 5
            if any(t == bl or (long_enough and (t.startswith(bl) or t.endswith(bl))) for t in tokens):
                add(UrlFinding("brand_mismatch", {"host": decoded, "brand": b.name}))
                hit_brand = b
                break
        if hit_brand:
            break

    keywords = set(rules.keywords)
    kw = sorted({t for t in tokens if t in keywords})
    if kw:
        add(UrlFinding("keyword_domain", {"host": decoded, "words": ", ".join(kw[:3])}))
    subdomains = len(host_labels) - len(reg.split("."))
    if subdomains > rules.max_subdomains:
        add(UrlFinding("many_subdomains", {"host": decoded}))
    if host.count("-") > rules.max_hyphens:
        add(UrlFinding("many_hyphens", {"host": decoded}))
    tld = host.rsplit(".", 1)[-1]
    if tld in kb.tlds.risky:
        add(UrlFinding("risky_tld", {"host": decoded, "tld": tld}))
    if any(_is_under(host, d) for d in kb.tlds.free_hosting):
        add(UrlFinding("free_hosting", {"host": decoded}))
    if not hit_brand:
        _text_brand_mismatch(report, mentioned)
    return report


def _text_brand_mismatch(report: UrlReport, mentioned: list[CompiledBrand]) -> None:
    for b in mentioned:
        if not any(_is_under(report.host, d) for d in b.official_domains):
            report.findings.append(UrlFinding("text_brand_mismatch", {"host": report.host, "brand": b.name}))
            return


def _analyse_upi(raw: str, start: int, end: int) -> UrlReport:
    report = UrlReport(raw, "upi", start, end, "upi", "upi")
    qs = parse_qs(raw.split("?", 1)[1] if "?" in raw else "")
    payee = qs.get("pa", [""])[0]
    amount = qs.get("am", [""])[0]
    params = {"payee": mask_handle(payee) if payee else "?", "amount": amount or "?"}
    report.findings.append(UrlFinding("upi_pay", params))
    return report


def mentioned_brands(kb: Knowledge, text: str) -> list[CompiledBrand]:
    return [b for b in kb.brands if b.alias_regex and b.alias_regex.search(text)]
