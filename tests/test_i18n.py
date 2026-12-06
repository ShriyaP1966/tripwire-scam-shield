import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLACEHOLDER = re.compile(r"\{(\w+)\}")


def load(lang):
    return json.loads((ROOT / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))


def test_hi_and_mr_have_every_english_key():
    en = load("en")
    for lang in ("hi", "mr"):
        other = load(lang)
        missing = sorted(set(en) - set(other))
        extra = sorted(set(other) - set(en))
        assert not missing, f"{lang} missing: {missing[:10]}"
        assert not extra, f"{lang} has keys not in en: {extra[:10]}"


def test_placeholders_match_across_languages():
    en = load("en")
    for lang in ("hi", "mr"):
        other = load(lang)
        for key, text in en.items():
            assert set(PLACEHOLDER.findall(text)) == set(PLACEHOLDER.findall(other[key])), (lang, key)


def test_no_empty_strings():
    for lang in ("en", "hi", "mr"):
        assert all(v.strip() for v in load(lang).values()), lang


def test_engine_keys_present_in_all_languages(kb):
    for lang in ("en", "hi", "mr"):
        missing = sorted(k for k in kb.label_keys() if k not in kb.i18n[lang])
        assert not missing, (lang, missing[:10])
