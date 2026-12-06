"""Evaluate Tripwire on the labelled synthetic corpus and measure latency.

Usage:
    python scripts/eval.py            # print results
    python scripts/eval.py --write    # also write data/evaluation.json (shown on the About tab)
    python scripts/eval.py --misses   # list misclassified ids (tuning split only, see below)

Honesty rules:
- The corpus has three splits. Weights and patterns may be tuned only by looking at "tuning" mistakes.
  "--misses" therefore lists tuning mistakes only; held-out results are reported as numbers.
- A message counts as flagged when its band is "suspicious" or "likely_scam".
- Every number is recomputed from the engine; nothing is hand-entered.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import ENGINE_VERSION  # noqa: E402
from app.engine import analyzer  # noqa: E402
from app.engine.knowledge import get_knowledge  # noqa: E402
from app.schemas import AnalyzeRequest  # noqa: E402

CORPUS = ROOT / "tests" / "fixtures" / "corpus.jsonl"
OUT = ROOT / "data" / "evaluation.json"
FLAGGED = ("suspicious", "likely_scam")
# heldout3: 30 new messages (16 Marathi) written and measured before the Marathi/Hinglish signal round.
#           Never used for tuning: the new signals came from misses on the earlier sets only.
# heldout2: batch written before an earlier tuning round; its misses informed the Marathi round.
# heldout:  first held-out batch; its three misses were later studied, so it is no longer blind.
SPLITS = ("heldout3", "heldout2", "heldout", "tuning")
BY_LANGUAGE = ("heldout3", "heldout2")
PERF_RUNS = 300
PERF_CHARS = 2000


def analyse(text: str):
    """Analyse one corpus message with the default context."""
    kb = get_knowledge()
    req = AnalyzeRequest(text=text)
    return analyzer._analyse(kb, req, analyzer.resolve_context(kb, req.context.model_dump()))


def load() -> list[dict]:
    """Read the labelled corpus."""
    return [json.loads(line) for line in CORPUS.read_text(encoding="utf-8").splitlines() if line.strip()]


def score(rows: list[dict]) -> dict:
    """Precision, recall, false-alarm rate and accuracy for a set of rows."""
    tp = sum(r["label"] == "scam" and r["flagged"] for r in rows)
    fp = sum(r["label"] == "legit" and r["flagged"] for r in rows)
    fn = sum(r["label"] == "scam" and not r["flagged"] for r in rows)
    tn = sum(r["label"] == "legit" and not r["flagged"] for r in rows)
    scams, legit = tp + fn, fp + tn

    def ratio(a: int, b: int) -> float | None:
        return round(a / b, 4) if b else None

    return {
        "n": len(rows),
        "scams": scams,
        "legit": legit,
        "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, scams),
        "false_alarm_rate": ratio(fp, legit),
        "accuracy": round((tp + tn) / len(rows), 4),
    }


def perf() -> tuple[float, float]:
    """Engine latency from scripts/bench.py, so the About page and the README use one method."""
    sys.path.insert(0, str(ROOT / "scripts"))
    from bench import CHARS, bench_engine

    assert CHARS == PERF_CHARS
    m = bench_engine(PERF_RUNS)
    return m["p95_ms"], m["p50_ms"]


def by_language(rows: list[dict]) -> dict:
    """Scores for each language in a split."""
    return {lang: score([r for r in rows if r["lang"] == lang]) for lang in sorted({r["lang"] for r in rows})}


def main() -> int:
    """Evaluate every split and optionally write data/evaluation.json."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--misses", action="store_true")
    args = ap.parse_args()

    rows = load()
    for r in rows:
        v = analyse(r["text"]).verdict
        r["band"], r["score"] = v.band, v.score
        r["flagged"] = v.band in FLAGGED

    split = {s: [r for r in rows if r["split"] == s] for s in SPLITS}
    result = {s: score(rs) for s, rs in split.items()}
    by_lang = {s: by_language(split[s]) for s in BY_LANGUAGE}
    p95, p50 = perf()

    for s in SPLITS:
        m = result[s]
        print(
            f"{s:8} n={m['n']:3}  precision={m['precision']}  recall={m['recall']}  "
            f"false_alarm={m['false_alarm_rate']}  accuracy={m['accuracy']}"
        )
    for s in BY_LANGUAGE:
        for lang, m in by_lang[s].items():
            print(f"  {s}/{lang:8} n={m['n']:2}  recall={m['recall']}  false_alarm={m['false_alarm_rate']}")
    print(f"latency  p50={p50} ms  p95={p95} ms  ({PERF_RUNS} runs, {PERF_CHARS} chars, see bench.py)")

    if args.misses:
        for r in split["tuning"] + split["heldout"] + split["heldout2"]:  # never heldout3
            if r["flagged"] != (r["label"] == "scam"):
                head = f"  MISS {r['id']} {r['label']:5} band={r['band']} score={r['score']}"
                print(head, repr(r["text"][:90]))

    if args.write:
        kb = get_knowledge()
        doc = {
            "generated": datetime.now(UTC).date().isoformat(),
            "engine_version": ENGINE_VERSION,
            "data_version": kb.data_version,
            "flagged_bands": list(FLAGGED),
            "heldout3": result["heldout3"],
            "heldout2": result["heldout2"],
            "heldout": result["heldout"],
            "tuning": result["tuning"],
            "by_language_heldout3": by_lang["heldout3"],
            "by_language_heldout2": by_lang["heldout2"],
            "p95_ms": p95,
            "p50_ms": p50,
            "perf_chars": PERF_CHARS,
        }
        OUT.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
