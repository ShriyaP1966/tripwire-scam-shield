"""The published evaluation must be reproducible from the corpus and the current engine."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("tw_eval", ROOT / "scripts" / "eval.py")
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)


def test_corpus_shape():
    rows = ev.load()
    assert len(rows) >= 180
    held = [r for r in rows if r["split"] == "heldout"]
    assert len(held) >= 30
    assert len([r for r in rows if r["split"] == "heldout2"]) >= 30
    assert {r["label"] for r in held} == {"scam", "legit"}
    assert len({r["id"] for r in rows}) == len(rows)
    assert len({r["text"] for r in rows}) == len(rows)
    assert {r["lang"] for r in rows} == {"en", "hi", "mr", "hinglish"}


def test_published_numbers_match_a_fresh_run():
    published = json.loads((ROOT / "data" / "evaluation.json").read_text(encoding="utf-8"))
    assert published["data_version"] == ev.get_knowledge().data_version, (
        "re-run: python scripts/eval.py --write"
    )
    rows = ev.load()
    for r in rows:
        r["flagged"] = ev.analyse(r["text"]).verdict.band in ev.FLAGGED
    for split in ev.SPLITS:
        fresh = ev.score([r for r in rows if r["split"] == split])
        assert fresh == published[split], (split, fresh, published[split])


def test_about_page_receives_evaluation(client):
    m = client.get("/api/meta").json()
    assert m["evaluation"]["heldout"]["n"] >= 30
    assert m["evaluation"]["p95_ms"] > 0
