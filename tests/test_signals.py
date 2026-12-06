import pytest


def fired(r):
    return {ln.id.split(":", 1)[1] for ln in r.ledger if ln.kind == "signal"}


@pytest.mark.parametrize(
    "text,signal",
    [
        ("Please share the OTP you received to verify.", "cred.otp"),
        ("Share the 6 digit code sent to your phone", "cred.otp"),
        ("अपना ओटीपी बताएं वरना खाता बंद हो जाएगा", "cred.otp"),
        ("तुमचा ओटीपी लगेच सांगा", "cred.otp"),
        ("apna otp batao jaldi", "cred.otp"),
        ("You are under digital arrest", "thr.digital_arrest"),
        ("Download AnyDesk now", "ra.app"),
        ("Transfer your money to the RBI safe account", "pay.safe_account"),
        ("Scan this QR code to receive Rs 5000", "pay.collect"),
        ("Pay registration fee of Rs 2000 to confirm your job", "pay.fee"),
        ("Do not tell anyone about this investigation", "sec.dont_tell"),
        ("कोणालाही सांगू नका", "sec.dont_tell"),
        ("Your parcel is on hold due to incomplete address", "pre.parcel"),
        ("बिजली बिल अपडेट नहीं हुआ है", "pre.bill"),
        ("वीज बिल भरले नाही तर वीज पुरवठा खंडित होईल", "thr.disconnect"),
        ("Guaranteed returns of 5% daily, join VIP group", "rew.returns"),
        ("Hi Mum this is my new number", "con.new_number"),
    ],
)
def test_signal_fires(analyse, text, signal):
    assert signal in fired(analyse(text))


@pytest.mark.parametrize(
    "text",
    [
        "Do not share your OTP with anyone.",
        "Never share your OTP, PIN or CVV.",
        "SBI never asks you to share OTP.",
        "आपका OTP किसी को न बताएं।",
        "ओटीपी कोणालाही सांगू नका.",
        "otp kisi ko mat batao",
    ],
)
def test_safety_notices_are_not_credential_requests(analyse, text):
    r = analyse(text)
    assert not {"cred.otp", "cred.pin_card"} & fired(r)
    assert not {"sec.dont_tell"} & fired(r)


def test_negation_is_clause_local(analyse):
    r = analyse("Do not share your OTP with anyone. Share OTP now to receive cashback.")
    assert "cred.otp" in fired(r)


def test_hindi_threat_with_nahi_to_is_not_negated(analyse):
    assert "cred.otp" in fired(analyse("ओटीपी बताएं नहीं तो खाता बंद हो जाएगा"))


def test_evidence_offsets_point_at_original_text(analyse):
    text = "URGENT!!  Share   the OTP now"
    r = analyse(text)
    spans = [e for e in r.evidence if e.ref == "signal:cred.otp"]
    assert spans and text[spans[0].start : spans[0].end].lower().startswith("share")


def test_entities_are_masked(analyse):
    r = analyse("Call 9876543210 or pay rahul99@ybl, mail me at someone@example.com")
    masked = {e.kind: e.masked for e in r.entities}
    assert masked["phone"] == "98••••••10"
    assert masked["upi"].startswith("ra") and "rahul99" not in masked["upi"]
    assert "someone" not in masked["email"]


def test_public_helpline_is_not_masked(analyse):
    r = analyse("Report cyber fraud by calling 1930")
    assert any(e.kind == "phone" and e.masked == "1930" for e in r.entities)


def test_language_detection(analyse):
    assert analyse("आपका खाता बंद हो जाएगा, तुरंत केवाईसी करें").language.detected == "hi"
    assert analyse("तुमचे खाते बंद होईल, लगेच केवायसी करा").language.detected == "mr"
    assert analyse("aapka khata band ho jayega turant kyc karo").language.detected == "hinglish"
    assert analyse("Your account will be blocked").language.detected == "en"


def test_ui_language_follows_request(analyse):
    r = analyse("Your account will be blocked today, share OTP", language="mr")
    assert r.language.ui == "mr"
    assert r.verdict.label == "बहुधा स्कॅम" or r.verdict.band != "likely_scam"
