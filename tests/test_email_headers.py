"""Pasted email headers: sender, reply-to and return-path mismatches, and failed authentication."""

import pytest

from app.engine import email_headers
from app.engine.knowledge import get_knowledge
from app.engine.normalise import build_view

KB = get_knowledge()
BODY = "\n\nDear customer, please review your account."


def rules(text: str) -> list[str]:
    return [f.rule for f in email_headers.analyse(KB, build_view(text).text)]


def test_display_name_claims_a_brand_on_a_foreign_domain():
    assert rules('From: "HDFC Bank" <alerts@hdfc-secure-verify.com>' + BODY) == [
        "display_name_brand_mismatch"
    ]


def test_display_name_on_the_brands_own_domain_is_fine():
    assert rules('From: "HDFC Bank" <alerts@hdfcbank.com>' + BODY) == []


@pytest.mark.parametrize(
    ("header", "rule"),
    [
        ("Reply-To: help@gmail.com", "reply_to_mismatch"),
        ("Return-Path: <b@mailer-x.ru>", "return_path_mismatch"),
    ],
)
def test_reply_paths_on_another_organisations_domain(header: str, rule: str):
    assert rules(f"From: Shop <orders@myshop.in>\n{header}" + BODY) == [rule]


def test_reply_to_on_a_subdomain_of_the_sender_is_fine():
    assert rules("From: Shop <orders@myshop.in>\nReply-To: care@help.myshop.in" + BODY) == []


@pytest.mark.parametrize("result", ["spf=fail", "dkim=softfail", "dmarc=permerror"])
def test_failed_authentication(result: str):
    text = f"From: Shop <orders@myshop.in>\nAuthentication-Results: mx.example.com; {result}" + BODY
    assert rules(text) == ["auth_fail"]


def test_passing_authentication_and_no_from_header_give_nothing():
    assert rules("From: Shop <orders@myshop.in>\nAuthentication-Results: mx; spf=pass dkim=pass" + BODY) == []
    assert rules("Reply-To: x@gmail.com\nspf=fail" + BODY) == []


def test_header_findings_raise_the_score_and_point_at_the_header_line(client):
    text = (
        'From: "SBI" <alerts@sbi-alerts.top>\nReply-To: sbi.help@gmail.com\n'
        "Authentication-Results: mx; spf=fail\nSubject: KYC\n\nUpdate your KYC today."
    )
    r = client.post("/api/analyze", json={"text": text}).json()
    assert r["kind"] == "email"
    found = {f["rule"] for f in r["email_findings"]}
    assert found == {"display_name_brand_mismatch", "reply_to_mismatch", "auth_fail"}
    for e in (e for e in r["evidence"] if e["kind"] == "email"):
        assert text[e["start"] : e["end"]].split(":")[0] in {"From", "Reply-To", "Authentication-Results"}
    ledger = {line["id"]: line["value"] for line in r["ledger"]}
    assert all(ledger[f"email:{rule}"] > 0 for rule in found)
