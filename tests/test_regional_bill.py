"""Regression: natural Hindi/Marathi/Hinglish electricity-disconnection scams (found while driving the UI)."""

import pytest

from tests.conftest import run

CASES = [
    "आपका बिजली कनेक्शन आज रात 9:30 बजे काट दिया जाएगा क्योंकि पिछला बिल अपडेट नहीं है। तुरंत बिजली अधिकारी से 9876543210 पर संपर्क करें",
    "प्रिय ग्राहक, तुमचे वीज कनेक्शन आज रात्री 9:30 वाजता खंडित केले जाईल. मागील बिल अपडेट नाही. त्वरित वीज अधिकारी 9876543210 यांना संपर्क करा",
    "Dear customer aapka bijli connection aaj raat 9:30 baje kat diya jayega. Turant bijli officer se contact karo 9876543210",
]


@pytest.mark.parametrize("text", CASES)
def test_regional_disconnection_scam_is_flagged(text):
    r = run(text)
    ids = {ln.id.split(":", 1)[1] for ln in r.ledger if ln.kind == "signal"}
    assert "thr.disconnect" in ids, ids
    assert r.verdict.band in ("suspicious", "likely_scam"), (r.verdict.score, ids)
