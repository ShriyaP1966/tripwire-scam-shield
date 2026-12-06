"""Check that every language file has the same keys and the same {placeholders} as English.

Usage: python scripts/check_i18n.py   (exit code 1 on any problem)
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLACEHOLDER = re.compile(r"\{(\w+)\}")


def main() -> int:
    """Compare every language with English; exit 1 on any missing key or placeholder."""
    files = sorted((ROOT / "i18n").glob("*.json"))
    tables = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in files}
    base = tables["en"]
    problems: list[str] = []
    for lang, table in tables.items():
        if lang == "en":
            continue
        problems += [f"{lang}: missing {k}" for k in sorted(set(base) - set(table))]
        problems += [f"{lang}: extra {k}" for k in sorted(set(table) - set(base))]
        for k in sorted(set(base) & set(table)):
            if sorted(PLACEHOLDER.findall(base[k])) != sorted(PLACEHOLDER.findall(table[k])):
                problems.append(f"{lang}: placeholders differ in {k}")
            if not table[k].strip():
                problems.append(f"{lang}: empty {k}")
    for line in problems:
        print(line)
    status = "OK" if not problems else f"{len(problems)} problems"
    print(f"{len(tables)} languages, {len(base)} keys each: {status}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
