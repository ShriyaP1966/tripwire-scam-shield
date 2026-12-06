import json
import shutil
from pathlib import Path

import pytest

from app.engine.extras import bundle
from app.engine.knowledge import DataError, load_knowledge
from tests.conftest import run

ROOT = Path(__file__).resolve().parents[1]
DIGITAL_ARREST_CHAT = (
    "Officer: This is Mumbai Police cyber cell calling about a parcel.\n"
    "Officer: An FIR is registered against you for money laundering.\n"
    "Officer: You are under digital arrest. Stay on the video call.\n"
    "Officer: Do not tell anyone. Transfer your savings to the RBI safe account."
)


def test_every_playbook_is_complete(kb):
    ex = bundle(kb)
    assert len(ex.playbooks) >= 10
    for pb in ex.playbooks.values():
        assert len(pb.stages) >= 2 and pb.breaker.question.en and len(pb.verifier.questions) == 3
        for lang in ("en", "hi", "mr"):
            assert pb.name.get(lang) and pb.safe_response.get(lang)


def test_resources_are_sourced_and_dated(kb):
    for r in bundle(kb).resources.values():
        assert r.source_url.startswith("https://") and r.last_verified


def test_unknown_signal_in_playbook_stops_startup(tmp_path):
    shutil.copytree(ROOT / "data", tmp_path / "data")
    shutil.copytree(ROOT / "i18n", tmp_path / "i18n")
    f = tmp_path / "data" / "playbooks" / "lottery.json"
    doc = json.loads(f.read_text(encoding="utf-8"))
    doc["stages"][0]["signals"].append("no.such_signal")
    f.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(DataError, match="no.such_signal"):
        load_knowledge(tmp_path / "data", tmp_path / "i18n")


def test_missing_plan_stops_startup(tmp_path):
    shutil.copytree(ROOT / "data", tmp_path / "data")
    shutil.copytree(ROOT / "i18n", tmp_path / "i18n")
    (tmp_path / "data" / "plans" / "paid.json").unlink()
    with pytest.raises(DataError, match="plans must exist"):
        load_knowledge(tmp_path / "data", tmp_path / "i18n")


def test_chat_advances_through_stages():
    r = run(DIGITAL_ARREST_CHAT)
    assert r.kind == "chat"
    assert r.playbook["id"] == "digital_arrest"
    assert r.playbook["current_stage"] == r.playbook["total_stages"]
    turns = [t["turn"] for t in r.playbook["timeline"]]
    assert turns == sorted(turns) and turns[0] == 1 and turns[-1] == 4


def test_single_message_gets_first_stage_and_forecast():
    r = run("Your parcel could not be delivered due to incomplete address. Update it within 12 hours.")
    assert r.playbook["id"] == "courier_customs"
    assert r.forecast["current_stage"] == 1
    assert r.forecast["next_move"] and r.forecast["breaker_question"]
    assert r.forecast["next_title"] == r.playbook["stages"][1]["title"]


def test_no_playbook_for_harmless_text():
    r = run("482913 is your OTP for login. Do not share it with anyone. -SBI")
    assert r.playbook is None and r.forecast is None and r.verifier is None and r.share_text is None


@pytest.mark.parametrize(
    "already", ["clicked", "replied", "shared_otp", "installed_app", "paid", "remote_access"]
)
def test_damage_control_follows_context_regardless_of_verdict(already):
    r = run("Hello, how are you doing today my friend?", context={"already": already})
    assert r.damage_control and r.damage_control["id"] == already
    assert r.damage_control["steps"][0]["when"] in ("now", "hour")


def test_paid_plan_starts_with_1930():
    r = run("Pay processing fee of Rs 4999 to claim your lottery prize", context={"already": "paid"})
    first = r.damage_control["steps"][0]
    assert any(res["value"] == "1930" for res in first["resources"])


def test_context_changes_advice():
    text = "Part time job: like YouTube videos and earn Rs 3000 per day. Pay registration fee of Rs 500."
    plain = {a["id"] for a in run(text).advice}
    student = {a["id"] for a in run(text, context={"persona": "student", "expecting": "job"}).advice}
    assert "persona.student" in student and "expect.job" in student
    assert "persona.student" not in plain


def test_known_sender_advice():
    r = run("Share the OTP you received right now", context={"known_sender": "yes"})
    assert "sender.known" in {a["id"] for a in r.advice}


def test_verifier_fills_brand():
    r = run("Your SBI KYC has expired, update at http://sbi-kyc.xyz now")
    assert r.verifier and all("{brand}" not in q for q in r.verifier["questions"])
    assert any("State Bank of India" in q for q in r.verifier["questions"])


def test_share_text_never_contains_the_message():
    secret = "ZQX-UNIQUE-7781"
    r = run(f"Your KYC expired {secret}. Share OTP now at http://sbi-kyc.xyz")
    assert r.share_text and secret.lower() not in r.share_text.lower()
    assert "1930" in r.share_text


def test_outputs_follow_language():
    r = run("Your KYC expired. Share OTP now at http://sbi-kyc.xyz", language="mr")
    assert r.playbook["name"] == bundle_name("kyc_expiry", "mr")


def bundle_name(pid, lang):
    from app.engine.knowledge import get_knowledge

    return bundle(get_knowledge()).playbooks[pid].name.get(lang)


def test_examples_are_labelled_and_classified(client):
    data = client.get("/api/examples").json()
    assert "synthetic" in data["note"].lower()
    for e in data["examples"]:
        band = client.post("/api/analyze", json={"text": e["text"]}).json()["verdict"]["band"]
        if e["label"] == "scam":
            assert band in ("likely_scam", "suspicious"), e["id"]
        else:
            assert band in ("no_strong_signs", "insufficient"), e["id"]


def test_library_endpoints(client):
    pbs = client.get("/api/playbooks?lang=hi").json()
    assert len(pbs) >= 10 and all(p["stages"] for p in pbs)
    assert client.get("/api/playbooks/digital_arrest").json()["id"] == "digital_arrest"
    assert client.get("/api/playbooks/nope").status_code == 404
    assert client.get("/api/playbooks?lang=fr").status_code == 422
    assert len(client.get("/api/plans").json()) == 6
    assert all(r["last_verified"] for r in client.get("/api/resources").json())
    assert client.get("/api/meta").json()["resources_last_verified"]
