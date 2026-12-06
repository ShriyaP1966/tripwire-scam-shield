"""Guards the "no hardcoding" rule: scam knowledge lives in data/ and i18n/, never in Python code."""

import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
# 0 and 1 are structural (empty sums, probabilities); 60 converts a per-minute rate to seconds.
ALLOWED_FLOATS = {0.0, 1.0, 60.0}


def _code_strings_and_floats() -> tuple[list[tuple[str, int, str]], list[tuple[str, int, float]]]:
    strings, floats = [], []
    for path in sorted(APP.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docstrings = {
            id(node.body[0].value)
            for node in ast.walk(tree)
            if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
            and node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
        }
        rel = path.relative_to(ROOT).as_posix()
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and id(node) not in docstrings:
                if isinstance(node.value, str):
                    strings.append((rel, node.lineno, node.value.lower()))
                elif isinstance(node.value, float):
                    floats.append((rel, node.lineno, node.value))
    return strings, floats


def _data_vocabulary() -> set[str]:
    """Words that only make sense as scam knowledge: brand names and aliases, bait words, risky TLDs."""
    data = ROOT / "data"
    brands = json.loads((data / "brands.json").read_text(encoding="utf-8"))["brands"]
    words = {b["name"].lower() for b in brands}
    words |= {d.lower() for b in brands for d in b["official_domains"]}
    words |= {
        k.lower() for k in json.loads((data / "url_rules.json").read_text(encoding="utf-8"))["keywords"]
    }
    words |= {f".{t}" for t in json.loads((data / "tlds.json").read_text(encoding="utf-8"))["risky"]}
    return {w for w in words if len(w) >= 4}


def test_no_scoring_weights_in_python():
    _, floats = _code_strings_and_floats()
    bad = [f"{f}:{ln} {v}" for f, ln, v in floats if v not in ALLOWED_FLOATS]
    assert not bad, f"weights belong in data/*.json, found float literals: {bad}"


def test_no_scam_vocabulary_in_python():
    strings, _ = _code_strings_and_floats()
    vocab = _data_vocabulary()
    assert len(vocab) > 50  # the check is only meaningful with a real vocabulary
    bad = [f"{f}:{ln} {w!r}" for f, ln, s in strings for w in vocab if w in s]
    assert not bad, f"brands, bait words and TLDs belong in data/, found in code: {bad[:10]}"


def test_signal_ids_only_referenced_from_data():
    strings, _ = _code_strings_and_floats()
    ids = set()
    for path in (ROOT / "data" / "signals").glob("*.json"):
        ids |= {s["id"] for s in json.loads(path.read_text(encoding="utf-8"))["signals"]}
    bad = [f"{f}:{ln} {s!r}" for f, ln, s in strings if s in ids]
    assert not bad, f"code must not special-case individual signals: {bad}"


def test_engine_has_no_network_client():
    """Pasted links are analysed as text and never fetched: no HTTP or socket client in app/."""
    banned = {"requests", "httpx", "urllib.request", "http.client", "socket", "aiohttp"}
    found = []
    for path in sorted(APP.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            found += [
                f"{path.name}: {n}"
                for n in names
                if n in banned or n.split(".")[0] in banned - {"urllib", "http"}
            ]
    assert not found, found
