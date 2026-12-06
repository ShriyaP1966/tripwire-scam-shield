"""Front-end static checks: served shell, CSP-compatible markup, complete UI translations, contrast."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
LANGS = ("en", "hi", "mr")
client = TestClient(create_app())


def _tables() -> dict[str, dict[str, str]]:
    return {lang: json.loads((ROOT / "i18n" / f"{lang}.json").read_text(encoding="utf-8")) for lang in LANGS}


def _sources() -> str:
    parts = [(WEB / "index.html").read_text(encoding="utf-8")]
    parts += [p.read_text(encoding="utf-8") for p in sorted((WEB / "js").glob("*.js"))]
    return "\n".join(parts)


def test_index_served_with_versioned_assets_and_csp():
    r = client.get("/")
    assert r.status_code == 200
    assert "__V__" not in r.text
    assert re.search(r'src="/js/app\.js\?v=[0-9a-f]{12}"', r.text)
    csp = r.headers["content-security-policy"]
    assert "'unsafe-inline'" not in csp and "'unsafe-eval'" not in csp
    assert r.headers["cache-control"] == "no-cache"


def test_versioned_assets_are_long_cached():
    v = re.search(r"\?v=([0-9a-f]{12})", client.get("/").text).group(1)
    r = client.get(f"/css/app.css?v={v}")
    assert r.status_code == 200
    assert "immutable" in r.headers["cache-control"]
    assert "max-age=0" in client.get("/js/dom.js").headers["cache-control"]


def test_markup_has_no_inline_script_style_or_handlers():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert "style=" not in html
    assert not re.search(r"<style", html)
    assert not re.search(r"\son[a-z]+=", html)
    for m in re.finditer(r"<script([^>]*)>(.*?)</script>", html, re.S):
        assert "src=" in m.group(1) and not m.group(2).strip()


def test_scripts_avoid_dangerous_sinks():
    js = "\n".join(p.read_text(encoding="utf-8") for p in (WEB / "js").glob("*.js"))
    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"):
        assert sink not in js, sink


def test_every_static_ui_key_exists_in_every_language():
    src = _sources()
    keys = set(re.findall(r'data-i18n(?:-[a-z]+)?="(ui\.[A-Za-z0-9_.]+)"', src))
    keys |= set(re.findall(r'["\'](ui\.[A-Za-z0-9_.]*[A-Za-z0-9_])["\']', src))
    assert len(keys) > 100
    tables = _tables()
    for lang in LANGS:
        missing = sorted(k for k in keys if k not in tables[lang])
        assert not missing, f"{lang}: {missing}"


def test_dynamic_ui_keys_cover_data_values():
    tables = _tables()
    ctx = client.get("/api/meta").json()["context"]
    needed = [f"ui.ctx.{field}.{v}" for field, values in ctx.items() for v in values]
    needed += [f"ui.ctx.{field}" for field in ctx]
    needed += [f"ui.kind.{k}" for k in ("auto", "sms", "email", "chat", "url")]
    needed += [f"ui.conf.{k}" for k in ("high", "medium", "low")]
    needed += [f"ui.lang.{k}" for k in ("en", "hi", "mr", "hinglish")]
    needed += [f"ui.result.suppressed.{k}" for k in ("guard", "hard_demand")]
    needed += [
        f"ui.xray.kind.{k}" for k in ("prior", "signal", "url", "email", "guard", "context", "counter")
    ]
    needed += [f"ui.practice.{k}" for k in ("scam", "legit")]
    needed += [f"ui.tab.{k}" for k in ("check", "xray", "playbooks", "help", "practice", "about")]
    for lang in LANGS:
        missing = [k for k in needed if k not in tables[lang]]
        assert not missing, f"{lang}: {missing}"


def test_ledger_kinds_and_suppression_reasons_are_translated():
    r = client.post(
        "/api/analyze",
        json={"text": "Your KYC expires today. Share the OTP to avoid account block: http://sbi-kyc.xyz/u"},
    ).json()
    tables = _tables()
    for line in r["ledger"]:
        assert f"ui.xray.kind.{line['kind']}" in tables["en"]
        if line.get("suppressed"):
            assert f"ui.result.suppressed.{line['suppressed']}" in tables["en"]


def test_ui_placeholders_match_across_languages():
    tables = _tables()
    for key, text in tables["en"].items():
        want = sorted(re.findall(r"\{(\w+)\}", text))
        for lang in ("hi", "mr"):
            assert sorted(re.findall(r"\{(\w+)\}", tables[lang][key])) == want, (lang, key)


def test_i18n_endpoint():
    assert client.get("/api/i18n/hi").json()["ui.tab.check"] == _tables()["hi"]["ui.tab.check"]
    assert client.get("/api/i18n/xx").status_code == 422


def _lum(hex_colour: str) -> float:
    rgb = [int(hex_colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _ratio(a: str, b: str) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _theme_tokens(css: str, selector: str) -> dict[str, str]:
    block = re.search(re.escape(selector) + r"\s*\{(.*?)\}", css, re.S).group(1)
    return dict(re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{6})\b", block))


PAIRS = [(fg, bg) for fg in ("ink", "ink-muted") for bg in ("paper", "surface", "sunk")]
PAIRS += [(tone, f"{tone}-bg") for tone in ("scam", "warn", "ok", "info")]
PAIRS += [(tone, "surface") for tone in ("scam", "warn", "ok", "info", "amber-ink", "navy-ink")]
PAIRS += [("ink", m) for m in ("mark", "mark-strong", "mark-counter")]


def test_text_colour_contrast_meets_wcag_aa():
    css = (WEB / "css" / "app.css").read_text(encoding="utf-8")
    light = _theme_tokens(css, ":root")
    dark = {**light, **_theme_tokens(css, ':root[data-theme="dark"]')}
    assert _ratio(light["on-navy"], light["navy"]) >= 4.5
    for name, tok in (("light", light), ("dark", dark)):
        for fg, bg in PAIRS:
            assert _ratio(tok[fg], tok[bg]) >= 4.5, (name, fg, bg, round(_ratio(tok[fg], tok[bg]), 2))


def test_every_script_parses_as_javascript():
    """No build step means no bundler to catch syntax errors; Node checks every file instead."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    files = sorted((ROOT / "web").rglob("*.js"))
    assert files
    for path in files:
        result = subprocess.run([node, "--check", str(path)], capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, f"{path.name}: {result.stderr}"
