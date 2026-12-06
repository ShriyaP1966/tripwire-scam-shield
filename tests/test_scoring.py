import math

from hypothesis import given, settings
from hypothesis import strategies as st

from app.engine.scoring import Line, aggregate, sigmoid
from tests.conftest import run

SCAM_PHRASES = [
    "Your account will be blocked within 24 hours",
    "Share the OTP you received",
    "You are under digital arrest",
    "Download AnyDesk now",
    "Pay processing fee of Rs 999",
    "You have won a lottery",
    "Do not tell anyone about this",
    "Your KYC has expired",
    "Click the link below",
    "This is Mumbai Police cyber cell",
    "Stay on the video call",
    "Transfer your money to the safe account",
    "visit http://sbi-kyc-update.xyz",
    "आपका खाता बंद हो जाएगा",
    "तुमचे केवायसी अपडेट नाही",
]
NEUTRAL = [
    "Hello",
    "See you tomorrow at the station",
    "Thanks for the update",
    "Rs 500 was paid at the shop",
    "Do not share your OTP with anyone",
    "Visit https://www.onlinesbi.sbi for details",
]


def test_ledger_sums_exactly_to_logit():
    for text in SCAM_PHRASES + NEUTRAL:
        r = run(". ".join([text, text, "Share the OTP now"]))
        total = sum(item.value for item in r.ledger)
        assert math.isclose(total, r.verdict.logit, abs_tol=1e-9), text


def test_score_is_sigmoid_of_logit_clamped():
    r = run("Share the OTP. Your account will be blocked. You are under digital arrest.")
    expected = round(100 * sigmoid(r.verdict.logit))
    assert r.verdict.score == min(99, max(1, expected))


def test_same_input_same_output():
    text = "Your KYC expired. Update at http://sbi-kyc.xyz and share OTP"
    assert run(text).model_dump() == run(text).model_dump()


@settings(max_examples=120, deadline=None)
@given(
    st.lists(st.sampled_from(SCAM_PHRASES + NEUTRAL), min_size=0, max_size=5),
    st.sampled_from(SCAM_PHRASES),
    st.integers(min_value=0, max_value=5),
)
def test_adding_a_scam_signal_never_lowers_score(parts, extra, pos):
    base = parts or ["Hello there"]
    before = run(". ".join(base) + ".")
    more = base[:]
    more.insert(min(pos, len(more)), extra)
    after = run(". ".join(more) + ".")
    assert after.verdict.logit >= before.verdict.logit - 1e-9
    assert after.verdict.score >= before.verdict.score


def test_repetition_has_diminishing_returns():
    once = run("Urgent! Act now.").verdict.logit
    many = run(" ".join(["Urgent! Act now! Immediately! Last chance! Final warning!"] * 20)).verdict.logit
    assert many - once < 1.0


def test_counter_evidence_cannot_override_credential_demand():
    r = run(
        "SBI never asks for OTP. Do not share your OTP with anyone. Now share the OTP to verify your account. "
        "Visit https://www.onlinesbi.sbi"
    )
    assert r.verdict.band in ("suspicious", "likely_scam")
    assert all(c.value == 0 for c in r.counter_evidence)


def test_counter_evidence_is_capped(kb):
    r = run("Rs 500 debited from A/c XX1234. Avl Bal Rs 900. Never share your OTP. Call 1930.")
    total = -sum(c.value for c in r.counter_evidence)
    assert 0 < total <= kb.scoring.counter_cap + 1e-9


def test_legit_alerts_are_not_flagged():
    for text in [
        "482913 is your OTP for login to SBI YONO. Do not share it with anyone. -SBI",
        "Rs 1,250.00 debited from A/c XX4521 on 05-12-26 to VPA swiggy@icici. Avl Bal Rs 18,220. Not you? Call 1800 1234 567 -HDFC Bank",
        "Your Amazon order #402-1234567 has been shipped and will arrive on Tuesday.",
    ]:
        assert run(text).verdict.band in ("no_strong_signs", "insufficient"), text


def test_short_text_is_not_enough_to_judge():
    assert run("ok").verdict.band == "insufficient"
    assert run("bit.ly/x").verdict.band != "insufficient"


def test_known_sender_counts_little_and_never_with_demand():
    base = run("Share the OTP now", context={"known_sender": "no"})
    known = run("Share the OTP now", context={"known_sender": "yes"})
    assert known.verdict.score <= base.verdict.score
    assert all(c.value == 0 for c in known.counter_evidence)


def test_category_cap_and_decay():
    lines = [Line(f"s{i}", "signal", "c", "k", 1.0) for i in range(5)]
    total = aggregate(lines, 1.4, 0.5, 3)
    assert total == 1.4
    assert math.isclose(sum(ln.value for ln in lines), 1.4, abs_tol=1e-9)


def test_what_would_change_is_computed():
    r = run("Share the OTP. Your account will be blocked today.")
    assert "/100" in r.verdict.what_would_change
