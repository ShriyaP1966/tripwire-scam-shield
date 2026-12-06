from app.api import analyze as analyze_route
from app.core.ratelimit import TokenBucket


def test_analyze_returns_full_shape(client):
    r = client.post("/api/analyze", json={"text": "Your SBI KYC expired. Share OTP at http://sbi-kyc.xyz"})
    assert r.status_code == 200
    body = r.json()
    for key in (
        "verdict",
        "ledger",
        "evidence",
        "tactics",
        "entities",
        "url_findings",
        "counter_evidence",
        "guard",
        "language",
        "engine_version",
        "data_version",
    ):
        assert key in body
    assert body["verdict"]["band"] == "likely_scam"
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["x-request-id"]


def test_blank_text_is_422_without_echo(client):
    r = client.post("/api/analyze", json={"text": "   ", "kind": "sms"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_input"
    r = client.post("/api/analyze", json={"text": "my secret SECRET-MARKER-42", "kind": "fax"})
    assert r.status_code == 422 and "SECRET-MARKER-42" not in r.text


def test_unknown_fields_and_bad_enums_rejected(client):
    assert client.post("/api/analyze", json={"text": "hi", "evil": 1}).status_code == 422
    assert client.post("/api/analyze", json={"text": "hi", "kind": "fax"}).status_code == 422
    r = client.post("/api/analyze", json={"text": "hi", "context": {"already": "nope"}})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_context"


def test_oversize_is_413(client):
    assert client.post("/api/analyze", json={"text": "a" * 8001}).status_code == 413
    big = b'{"text": "' + b"a" * 100_000 + b'"}'
    assert (
        client.post("/api/analyze", content=big, headers={"content-type": "application/json"}).status_code
        == 413
    )


def test_rate_limit_returns_429_with_retry_after(client, monkeypatch):
    monkeypatch.setattr(analyze_route, "_bucket", TokenBucket(2))
    codes = [client.post("/api/analyze", json={"text": "hello there friend"}).status_code for _ in range(4)]
    assert codes[:2] == [200, 200] and codes[-1] == 429
    r = client.post("/api/analyze", json={"text": "hello there friend"})
    assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1


def test_token_bucket_refills():
    b = TokenBucket(60)
    for _ in range(60):
        assert b.take("ip", now=0.0) == 0
    assert b.take("ip", now=0.0) > 0
    assert b.take("ip", now=1.5) == 0


def test_meta(client):
    body = client.get("/api/meta").json()
    assert body["counts"]["signals"] > 20 and body["languages"] == ["en", "hi", "mr"]


def test_no_cors_headers(client):
    r = client.options(
        "/api/analyze", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}
    )
    assert "access-control-allow-origin" not in r.headers


def test_unknown_api_route_is_json_404(client):
    r = client.get("/api/nothing-here")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
