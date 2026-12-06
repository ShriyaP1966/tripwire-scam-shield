"""Latency benchmark for 2,000-character inputs.

Usage:
    python scripts/bench.py                 # default: 300 runs per layer
    python scripts/bench.py --runs 1000
    python scripts/bench.py --json          # machine-readable output

Two layers are timed, both in-process (no network), each over a mix of realistic inputs:
  engine  analyzer._analyse() directly, with the result cache bypassed
  api     POST /api/analyze through the full ASGI app: validation, middleware, scoring, JSON.
          Each request is made unique, so the result cache never helps.

Inputs are padded or trimmed to exactly 2,000 characters: an English SMS scam, a Hindi scam,
a multi-turn chat with links, and a genuine bank alert. Numbers depend on the machine; the README
quotes a run on a laptop and the CI log shows a run on a GitHub runner.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("TRIPWIRE_RATE_LIMIT_PER_MIN", "1000000")  # the benchmark is one client
os.environ.setdefault("TRIPWIRE_LOG_LEVEL", "WARNING")  # keep per-request log lines out of the timing

from app.engine import analyzer  # noqa: E402
from app.engine.knowledge import get_knowledge  # noqa: E402
from app.schemas import AnalyzeRequest  # noqa: E402

CHARS = 2000
BASES = {
    "en_sms": "Dear customer, your SBI account KYC is pending and will be blocked today. Update now at "
    "http://sbi-kyc-update.xyz/login and share the OTP to verify. Call 9876543210. ",
    "hi_sms": "प्रिय ग्राहक, आपका केवाईसी अपडेट नहीं है। आपका खाता आज बंद हो जाएगा। तुरंत लिंक पर क्लिक करें "
    "http://sbi-kyc.click/hi और OTP बताएं। ",
    "chat": "Them: Hello sir, this is Inspector Rathod, Mumbai Cyber Crime.\n"
    "Them: You are under digital arrest. Stay on this video call and do not tell anyone.\n"
    "Me: What should I do?\n"
    "Them: Transfer your savings to the RBI safe account at https://bit.ly/rbi-verify for verification.\n",
    "genuine": "Rs 2,500.00 debited from A/c XX4521 on 05-12-26 to VPA swiggy@icici. Not you? Call 1800 1234 "
    "from the number on your card. -SBI. Your OTP is 482913, do not share it with anyone. ",
}


def make(base: str, i: int) -> str:
    """Repeat ``base`` to exactly CHARS characters, unique per run ``i``."""
    text = (base * (CHARS // len(base) + 2))[: CHARS - 6]
    return f"{text} #{i:04d}"[:CHARS]  # unique per run, exactly CHARS characters


def summarise(ms: list[float]) -> dict[str, float]:
    """Percentiles, max and mean of timings in milliseconds."""
    s = sorted(ms)

    def pct(p: float) -> float:
        return round(s[min(len(s) - 1, round(p * (len(s) - 1)))], 2)

    return {
        "runs": len(s),
        "p50_ms": pct(0.50),
        "p95_ms": pct(0.95),
        "p99_ms": pct(0.99),
        "max_ms": round(s[-1], 2),
        "mean_ms": round(statistics.fmean(s), 2),
    }


def bench_engine(runs: int) -> dict[str, float]:
    """Time the engine directly over ``runs`` unique inputs."""
    kb = get_knowledge()
    texts = [make(BASES[k], i) for i in range(runs) for k in (list(BASES)[i % len(BASES)],)]
    analyzer._analyse(kb, AnalyzeRequest(text=texts[0]), analyzer.resolve_context(kb, {}))  # warm-up
    out = []
    for text in texts:
        req = AnalyzeRequest(text=text)
        t0 = time.perf_counter()
        analyzer._analyse(kb, req, analyzer.resolve_context(kb, req.context.model_dump()))
        out.append((time.perf_counter() - t0) * 1000)
    return summarise(out)


def bench_api(runs: int) -> dict[str, float]:
    """Time POST /api/analyze through the full ASGI app over ``runs`` unique inputs."""
    from fastapi.testclient import TestClient

    from app.main import create_app

    client = TestClient(create_app())
    keys = list(BASES)
    client.post("/api/analyze", json={"text": make(BASES["en_sms"], 9999)})  # warm-up
    out = []
    for i in range(runs):
        body = {"text": make(BASES[keys[i % len(keys)]], i)}
        t0 = time.perf_counter()
        r = client.post("/api/analyze", json=body)
        out.append((time.perf_counter() - t0) * 1000)
        if r.status_code != 200:
            raise SystemExit(f"unexpected status {r.status_code}: {r.text[:200]}")
    return summarise(out)


def main() -> int:
    """Run both layers and print a table or JSON."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=300)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    result = {
        "chars": CHARS,
        "machine": f"{platform.system()} {platform.machine()}, Python {platform.python_version()}",
        "engine": bench_engine(args.runs),
        "api": bench_api(args.runs),
    }
    if args.json:
        print(json.dumps(result, indent=2))
        return 0
    print(f"Tripwire latency, {CHARS}-character inputs, {args.runs} runs per layer ({result['machine']})")
    print(f"{'layer':8} {'p50':>8} {'p95':>8} {'p99':>8} {'max':>8}")
    for layer in ("engine", "api"):
        m = result[layer]
        print(f"{layer:8} {m['p50_ms']:>6} ms {m['p95_ms']:>5} ms {m['p99_ms']:>5} ms {m['max_ms']:>5} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
