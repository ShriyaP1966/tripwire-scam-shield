# Contributing

Thanks for helping. Tripwire is small on purpose, so please keep changes focused.

## Set up

```bash
python -m venv .venv && . .venv/bin/activate      # Windows Git Bash: . .venv/Scripts/activate
make install                                       # or: pip install -r requirements-dev.txt
make run                                           # http://127.0.0.1:8000
```

## Before you open a pull request

```bash
make check       # ruff lint + format, mypy --strict, tests with coverage, i18n parity, pip-audit
make preflight   # the release gate CI also runs
```

## House rules

- **Knowledge goes in data, not code.** Signals, weights, brands, TLDs, playbooks, plans, helplines, advice and UI strings belong in `data/` or `i18n/`. A test fails if they appear in Python.
- **Every UI string goes in all three languages** (`i18n/en.json`, `hi.json`, `mr.json`).
- **Patterns must be ReDoS-safe.** No `*`, bounded repeats only. The app refuses to start otherwise.
- **Keep it honest.**
  - Evaluate with `python scripts/eval.py`.
  - Never tune on the held-out splits.
  - Report misses rather than hiding them.
- **No personal data.** Test messages are synthetic, with fictitious numbers and links.
- **Front end:** use `h()` / `s()` from `dom.js`, never `innerHTML`. No inline scripts or styles (the CSP forbids them).
- Functions stay small: cyclomatic complexity ≤ 10. Public functions have docstrings (Python) or JSDoc (JS).

## Reporting a missed scam or a false alarm

Open an issue with a **synthetic or redacted** version of the message, the score you got and the score you expected.
For security issues, see [SECURITY.md](SECURITY.md).
