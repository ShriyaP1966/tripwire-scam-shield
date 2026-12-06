"""Installable app: manifest, service worker rules and the Android share target."""

import re
import struct
from pathlib import Path
from urllib.parse import unquote

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
WEB = Path(__file__).resolve().parents[1] / "web"


def test_manifest_is_installable_and_declares_share_target():
    r = client.get("/manifest.webmanifest")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/manifest+json")
    assert r.headers["cache-control"] == "no-cache"
    m = r.json()
    assert m["name"] and m["short_name"] == "Tripwire"
    assert m["start_url"] == "/#/check" and m["display"] == "standalone"
    sizes = {(i["sizes"], i["purpose"]) for i in m["icons"]}
    assert {("192x192", "any"), ("512x512", "any"), ("512x512", "maskable")} <= sizes
    st = m["share_target"]
    assert st["action"] == "/share" and st["method"] == "POST"
    assert st["params"]["text"] == "text"


def test_manifest_icons_exist_with_declared_size():
    for icon in client.get("/manifest.webmanifest").json()["icons"]:
        r = client.get(icon["src"])
        assert r.status_code == 200, icon["src"]
        assert "immutable" in r.headers["cache-control"]
        if icon["type"] == "image/png":
            w, h = struct.unpack(">II", r.content[16:24])  # PNG IHDR width and height
            assert f"{w}x{h}" == icon["sizes"]


def test_index_links_manifest():
    html = client.get("/").text
    assert re.search(r'<link rel="manifest" href="/manifest.webmanifest"\s?/?>', html)


def test_csp_allows_same_origin_worker_and_manifest_only():
    csp = client.get("/").headers["content-security-policy"]
    assert "worker-src 'self'" in csp
    assert "manifest-src 'self'" in csp


def test_service_worker_served_from_root_and_revalidated():
    r = client.get("/sw.js?v=test")
    assert r.status_code == 200
    assert "javascript" in r.headers["content-type"]
    assert r.headers["cache-control"] == "no-cache"


def test_service_worker_never_caches_api_or_pages():
    src = (WEB / "sw.js").read_text(encoding="utf-8")
    assert "STATIC_PATH = /^\\/(css|js|assets)\\//" in src
    assert 'url.searchParams.has("v")' in src  # only content-addressed URLs
    assert src.count("cache.put(") == 1  # the one put sits behind the static-path check
    assert "/api/" not in re.sub(r"//.*", "", src)  # no code path mentions the API
    assert "localStorage" not in src and "indexedDB" not in src


def _share(body: dict) -> str:
    r = client.post("/share", data=body, follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["cache-control"] == "no-store"
    return r.headers["location"]


def test_share_fallback_moves_text_into_fragment():
    loc = _share({"title": "WhatsApp", "text": "Your KYC expires today http://x.xyz", "url": "http://x.xyz"})
    assert loc.startswith("/#/check?share=")
    assert "?" not in loc.split("#")[0]  # nothing in the part of the URL a server would see
    assert unquote(loc.split("share=", 1)[1]) == "Your KYC expires today http://x.xyz"


def test_share_fallback_uses_title_only_when_nothing_else():
    loc = _share({"title": "Pay Rs 10 now"})
    assert unquote(loc.split("share=", 1)[1]) == "Pay Rs 10 now"
    assert _share({}) == "/#/check"


def test_share_fallback_keeps_unicode_and_caps_length():
    hindi = ("आपका खाता बंद हो जाएगा " * 400)[:8000]  # a full-length Hindi share, ~70 KB percent-encoded
    assert unquote(_share({"text": hindi}).split("share=", 1)[1]) == hindi.strip()
    long = unquote(_share({"text": "a" * 9000}).split("share=", 1)[1])
    assert len(long) == 8000


def test_share_fallback_keeps_identical_text_and_link_once():
    loc = _share({"text": "http://sbi-kyc.xyz", "url": "http://sbi-kyc.xyz"})
    assert unquote(loc.split("share=", 1)[1]) == "http://sbi-kyc.xyz"
