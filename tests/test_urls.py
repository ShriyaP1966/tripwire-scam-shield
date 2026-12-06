import pytest

from app.engine import urls
from app.engine.normalise import build_view


def findings(kb, text):
    text = build_view(text).text
    mentioned = urls.mentioned_brands(kb, text)
    return {
        f.rule
        for raw, s, e in urls.extract_urls(kb, text)
        for f in urls.analyse_url(kb, raw, s, e, mentioned).findings
    }


@pytest.mark.parametrize(
    "host,expected",
    [
        ("www.onlinesbi.sbi", "onlinesbi.sbi"),
        ("netbanking.hdfcbank.com", "hdfcbank.com"),
        ("a.b.incometax.gov.in", "incometax.gov.in"),
        ("x.sbi.co.in", "sbi.co.in"),
        ("evil.github.io", "evil.github.io"),
        ("foo.org.in", "foo.org.in"),
        ("sbi.bank.in", "sbi.bank.in"),
    ],
)
def test_registrable_domain(kb, host, expected):
    assert urls.registrable(kb, host) == expected


@pytest.mark.parametrize(
    "text,rule",
    [
        ("go to bit.ly/abc123", "shortener"),
        ("http://hdfcbank-secure-login.xyz/verify", "brand_mismatch"),
        ("http://hdfcbank-secure-login.xyz/verify", "risky_tld"),
        ("https://0nlinesbi.co/login", "lookalike"),
        ("https://paytrn.com", "lookalike"),
        ("https://amazom.in/offer", "lookalike"),
        ("https://" + "sb\u0456".encode("idna").decode() + ".co.in", "punycode"),
        ("https://sbі.co.in/kyc", "homograph"),
        ("http://192.168.10.5/login", "ip_host"),
        ("https://www.sbi.co.in@evil.example.com/", "userinfo"),
        ("http://example.com/app/update.apk", "apk_link"),
        ("upi://pay?pa=abc@ybl&am=999", "upi_pay"),
        ("SBI: verify at https://kyc-verify-now.com", "text_brand_mismatch"),
        ("https://my-bank-help.netlify.app", "free_hosting"),
        ("https://a.b.c.d.e.example.com", "many_subdomains"),
    ],
)
def test_url_rule_fires(kb, text, rule):
    assert rule in findings(kb, text)


@pytest.mark.parametrize(
    "text",
    [
        "https://www.onlinesbi.sbi/",
        "https://netbanking.hdfcbank.com/netbanking/",
        "https://www.incometax.gov.in/iec/foportal/",
        "https://www.amazon.in/gp/your-account",
        "https://cybercrime.gov.in",
    ],
)
def test_official_domains_have_no_findings(kb, text):
    assert findings(kb, text) == set()


def test_emails_and_amounts_are_not_urls(kb):
    assert urls.extract_urls(kb, "mail alerts.sbi@gmail.com or pay rs.500 e.g. now") == []


def test_urls_are_never_fetched(kb, monkeypatch):
    import socket

    def boom(*a, **k):
        raise AssertionError("network access attempted")

    monkeypatch.setattr(socket, "getaddrinfo", boom)
    monkeypatch.setattr(socket, "create_connection", boom)
    assert findings(kb, "http://sbi-kyc.xyz/login and https://bit.ly/x")


def test_osa_distance():
    assert urls.osa_distance("paytm", "patym") == 1
    assert urls.osa_distance("amazon", "amazon") == 0
    assert urls.osa_distance("abc", "xyz") == 3
