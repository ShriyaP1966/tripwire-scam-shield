"""Settings parsing, masking, rate-limit memory bounds and error handling."""

import pytest
from fastapi.testclient import TestClient

from app.core import config
from app.core.ratelimit import TokenBucket, retry_after_header
from app.engine.redact import mask_any, mask_handle, mask_phone
from app.main import create_app


def test_bad_integer_setting_fails_fast(monkeypatch):
    monkeypatch.setenv("TRIPWIRE_MAX_INPUT_CHARS", "lots")
    config.get_settings.cache_clear()
    try:
        with pytest.raises(ValueError, match="TRIPWIRE_MAX_INPUT_CHARS must be an integer"):
            config.get_settings()
    finally:
        monkeypatch.delenv("TRIPWIRE_MAX_INPUT_CHARS")
        config.get_settings.cache_clear()


def test_masking_keeps_only_a_hint():
    assert mask_phone("98765 43210") == "98••••••10"
    assert mask_phone("1930", frozenset({"1930"})) == "1930"
    assert mask_phone("12345") == "1••••"
    assert mask_handle("rahul@okaxis") == "ra•••@okaxis"
    assert mask_handle("abc@ybl") == "a•••@ybl"
    assert mask_handle("nohandle") == "no•••"
    assert mask_any("amount", "Rs 500") == "Rs 500"


def test_rate_limiter_refills_and_forgets_idle_clients():
    bucket = TokenBucket(per_minute=2, max_clients=2)
    assert bucket.take("a", now=0) == 0 and bucket.take("a", now=0) == 0
    assert bucket.take("a", now=0) == pytest.approx(30.0)  # one token every 30 s
    assert bucket.take("a", now=30) == 0
    for i, key in enumerate(["b", "c", "d"]):
        bucket.take(key, now=1000 + i)
    assert "a" not in bucket._buckets  # idle long enough to be full again: dropped
    assert retry_after_header(0.2) == "1" and retry_after_header(29.1) == "30"


def test_unhandled_errors_are_generic_and_never_echo_input(monkeypatch):
    from app.api import analyze as analyze_route

    def boom(*_args, **_kwargs):
        raise RuntimeError("secret detail 9876543210")

    monkeypatch.setattr(analyze_route, "analyse", boom)
    client = TestClient(create_app(), raise_server_exceptions=False)
    r = client.post("/api/analyze", json={"text": "Call 9876543210 now to claim"})
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "internal_error"
    assert "9876543210" not in r.text and "secret" not in r.text


def test_wrong_method_and_unknown_path_are_structured_errors():
    client = TestClient(create_app())
    r = client.put("/api/analyze", json={"text": "hello"})
    assert r.status_code == 405 and r.json()["error"]["code"] == "method_not_allowed"
    r = client.get("/api/nope")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
