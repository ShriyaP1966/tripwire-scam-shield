"""Static URL analyser. URLs are never fetched (no SSRF, no tipping off the scammer)."""

from __future__ import annotations

import contextlib
import ipaddress
import re
from dataclasses import dataclass, field
from urllib.parse import SplitResult, parse_qs, urlsplit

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
    """One URL rule that fired, with its parameters."""

    rule: str
    params: dict[str, str] = field(default_factory=dict)


@dataclass
class UrlReport:
    """Everything found about one link."""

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
        """True when any rule fired for this link."""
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
    """Map a domain label to its confusable skeleton, for lookalike checks."""
    s = "".join(kb.confusable_chars.get(ch, ch) for ch in label)
    for seq, rep in kb.confusable_sequences.items():
        s = s.replace(seq, rep)
    return s


def registrable(kb: Knowledge, host: str) -> str:
    """Registrable domain of ``host``, aware of multi-part suffixes such as .co.in."""
    labels = host.split(".")
    for k in range(len(labels) - 1, 0, -1):
        if ".".join(labels[-k:]) in kb.multi_label_suffixes and len(labels) > k:
            return ".".join(labels[-k - 1 :])
    return ".".join(labels[-2:]) if len(labels) >= 2 else host


def is_under(host: str, domain: str) -> bool:
    """True when ``host`` is ``domain`` or one of its subdomains."""
    return host == domain or host.endswith("." + domain)


def official_brand(kb: Knowledge, host: str) -> CompiledBrand | None:
    """The brand whose official domain ``host`` belongs to, if any."""
    for b in kb.brands:
        if any(is_under(host, d) for d in b.official_domains):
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
    """Find links and bare domains in the text, with their positions."""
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


STANDARD_PORTS = (80, 443)
TOKEN_SPLIT = re.compile(r"[-_.\d]")


def _parse(raw: str) -> tuple[str, SplitResult | None, str, int | None]:
    """Scheme, parsed parts, host and port of a link; a bare domain gets no scheme."""
    candidate = raw.replace("hxxp", "http", 1)
    scheme = candidate.split("://", 1)[0] if "://" in candidate else ""
    if not scheme:
        candidate = "http://" + candidate
    try:
        parts = urlsplit(candidate)
        return scheme, parts, (parts.hostname or "").rstrip("."), parts.port
    except ValueError:
        return scheme, None, "", None


def _transport_findings(report: UrlReport, parts: SplitResult | None, scheme: str, port: int | None) -> None:
    """Userinfo trick, odd port, plain http and .apk downloads."""
    host, add = report.host, report.findings.append
    if parts and "@" in parts.netloc:
        add(UrlFinding("userinfo", {"host": host}))
    if port and port not in STANDARD_PORTS:
        add(UrlFinding("nonstandard_port", {"host": host, "port": str(port)}))
    if scheme == "http":
        add(UrlFinding("plain_http", {"host": host}))
    if parts and parts.path.lower().endswith(".apk"):
        add(UrlFinding("apk_link", {"host": host}))


def _early_exit(kb: Knowledge, report: UrlReport, mentioned: list[CompiledBrand]) -> bool:
    """Shorteners, group invites, official and known-safe domains need no deeper checks."""
    host, reg, rules = report.host, report.registrable, kb.url_rules
    if host in kb.shorteners or reg in kb.shorteners:
        report.findings.append(UrlFinding("shortener", {"host": host}))
        _text_brand_mismatch(report, mentioned)
        return True
    if any(is_under(host, d) for d in rules.group_invite_domains):
        report.findings.append(UrlFinding("group_invite", {"host": host}))
        return True
    brand = official_brand(kb, host)
    if brand:
        report.official_brand = brand.name
        return True
    return any(is_under(host, d) for d in rules.known_safe_domains)


def _script_findings(report: UrlReport, decoded: str) -> None:
    """Punycode and labels that mix Latin with another script."""
    if "xn--" in report.host:
        report.findings.append(UrlFinding("punycode", {"host": decoded}))
    if any(NON_LATIN_LETTER.search(label) and LATIN.search(label) for label in decoded.split(".")):
        report.findings.append(UrlFinding("mixed_script", {"host": decoded}))


def _brand_rule(
    kb: Knowledge, reg_label: str, skel: str, tokens: list[str], label: str, exotic: bool
) -> str | None:
    """Which brand rule (homograph, lookalike, brand_mismatch) one brand label triggers, if any."""
    rules = kb.url_rules
    if reg_label != label:
        if skel == label:
            return "homograph" if exotic else "lookalike"
        d = osa_distance(reg_label, label, 2)
        if (d == 1 and len(label) >= rules.lookalike_min_len_d1) or (
            d == 2 and len(label) >= rules.lookalike_min_len_d2
        ):
            return "lookalike"
    affix = len(label) >= rules.brand_affix_min_len
    if any(t == label or (affix and (t.startswith(label) or t.endswith(label))) for t in tokens):
        return "brand_mismatch"
    return None


def _brand_finding(kb: Knowledge, report: UrlReport, decoded: str, reg_label: str, tokens: list[str]) -> bool:
    """Add the first brand impersonation found in the domain; True if one was found."""
    exotic = bool(NON_LATIN_LETTER.search(reg_label)) or "xn--" in report.host
    skel = skeleton(kb, reg_label)
    for b in kb.brands:
        for label in b.labels:
            if len(label) < kb.url_rules.brand_token_min_len:
                continue
            rule = _brand_rule(kb, reg_label, skel, tokens, label, exotic)
            if rule:
                report.findings.append(UrlFinding(rule, {"host": decoded, "brand": b.name}))
                return True
    return False


def _shape_findings(kb: Knowledge, report: UrlReport, decoded: str, tokens: list[str]) -> None:
    """Bait words, many subdomains or hyphens, risky TLDs and free hosting."""
    rules, host, add = kb.url_rules, report.host, report.findings.append
    keywords = set(rules.keywords)
    kw = sorted({t for t in tokens if t in keywords})
    if kw:
        add(UrlFinding("keyword_domain", {"host": decoded, "words": ", ".join(kw[:3])}))
    if len(decoded.split(".")) - len(report.registrable.split(".")) > rules.max_subdomains:
        add(UrlFinding("many_subdomains", {"host": decoded}))
    if host.count("-") > rules.max_hyphens:
        add(UrlFinding("many_hyphens", {"host": decoded}))
    tld = host.rsplit(".", 1)[-1]
    if tld in kb.tlds.risky:
        add(UrlFinding("risky_tld", {"host": decoded, "tld": tld}))
    if any(is_under(host, d) for d in kb.tlds.free_hosting):
        add(UrlFinding("free_hosting", {"host": decoded}))


def _domain_tokens(kb: Knowledge, decoded: str, reg: str) -> list[str]:
    """Words in the host left of the public suffix, for brand and bait-word checks."""
    labels = decoded.split(".")
    suffix_labels = len(reg.split(".")) - 1
    return [t for label in labels[: len(labels) - suffix_labels] for t in TOKEN_SPLIT.split(label) if t]


def analyse_url(kb: Knowledge, raw: str, start: int, end: int, mentioned: list[CompiledBrand]) -> UrlReport:
    """Run every static URL rule on one link. The link is never fetched."""
    if raw.replace("hxxp", "http", 1).startswith("upi://"):
        return _analyse_upi(raw, start, end)
    scheme, parts, host, port = _parse(raw)
    report = UrlReport(raw, host, start, end, scheme, registrable(kb, host) if host else "")
    if not host:
        return report
    if parts and "@" in parts.netloc and _ip_host(host):
        report.findings.append(UrlFinding("userinfo", {"host": host}))
    if _ip_host(host):
        report.findings.append(UrlFinding("ip_host", {"host": host}))
        return report
    _transport_findings(report, parts, scheme, port)
    if _early_exit(kb, report, mentioned):
        return report
    decoded = _decode_host(host)
    _script_findings(report, decoded)
    tokens = _domain_tokens(kb, decoded, report.registrable)
    reg_label = registrable(kb, decoded).split(".")[0]
    impersonates = _brand_finding(kb, report, decoded, reg_label, tokens)
    _shape_findings(kb, report, decoded, tokens)
    if not impersonates:
        _text_brand_mismatch(report, mentioned)
    return report


def _text_brand_mismatch(report: UrlReport, mentioned: list[CompiledBrand]) -> None:
    for b in mentioned:
        if not any(is_under(report.host, d) for d in b.official_domains):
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
    """Brands named anywhere in the text, used for brand-mismatch checks."""
    return [b for b in kb.brands if b.alias_regex and b.alias_regex.search(text)]
