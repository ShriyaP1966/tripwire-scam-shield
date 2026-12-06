import json
import re
from pathlib import Path

import pytest

from app.engine.knowledge import DataError, check_pattern, load_knowledge

ROOT = Path(__file__).resolve().parents[1]


def test_knowledge_loads_and_is_versioned(kb):
    assert kb.signals and kb.categories and kb.brands
    assert re.match(r"^\d{4}\.\d{2}\.\d{2}\.\d+\+[0-9a-f]{10}$", kb.data_version)


@pytest.mark.parametrize(
    "bad",
    [r"a*", r"(ab)+", r"x+", r"(?:a|b){1,9}", r"a{1,500}", r"a{3,}", r"\D", "[abc"],
)
def test_unsafe_patterns_rejected(bad):
    with pytest.raises(DataError):
        check_pattern(bad, "test")


@pytest.mark.parametrize("ok", [r"\s+", r"a{0,30}?", r"(?:a|b)?", r"[^.\n]{0,25}", r"\d{1,3}\s{0,2}%"])
def test_safe_patterns_accepted(ok):
    check_pattern(ok, "test")


def test_every_data_pattern_is_safe():
    for path in (ROOT / "data" / "signals").glob("*.json"):
        doc = json.loads(path.read_text(encoding="utf-8"))
        for sig in doc["signals"]:
            for pats in sig["patterns"].values():
                for p in pats:
                    check_pattern(p, sig["id"])


def test_invalid_data_stops_startup(tmp_path):
    import shutil

    data = tmp_path / "data"
    shutil.copytree(ROOT / "data", data)
    i18n = tmp_path / "i18n"
    shutil.copytree(ROOT / "i18n", i18n)
    f = data / "signals" / "urgency.json"
    doc = json.loads(f.read_text(encoding="utf-8"))
    doc["signals"][0]["patterns"]["en"].append("(a+)+$")
    f.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(DataError):
        load_knowledge(data, i18n)


def test_missing_i18n_key_stops_startup(tmp_path):
    import shutil

    shutil.copytree(ROOT / "data", tmp_path / "data")
    shutil.copytree(ROOT / "i18n", tmp_path / "i18n")
    en = tmp_path / "i18n" / "en.json"
    doc = json.loads(en.read_text(encoding="utf-8"))
    doc.pop("signal.cred.otp")
    en.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(DataError, match="signal.cred.otp"):
        load_knowledge(tmp_path / "data", tmp_path / "i18n")


def test_brand_domains_are_lowercase_hosts(kb):
    for b in kb.brands:
        for d in b.official_domains:
            assert d == d.lower() and "." in d and "/" not in d, (b.id, d)
