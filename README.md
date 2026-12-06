# Tripwire

**Catch the scam before its next move.** An explainable scam shield: paste a suspicious message, email,
link or chat and Tripwire shows how risky it is, the exact words and links behind that verdict, which scam
script is running, what the scammer is likely to ask for next, and what to do, in English, Hindi and Marathi.

> Work in progress for PromptWars x Sphoorthy Engineering College. Full documentation follows.

## Run locally

```bash
python -m venv .venv
. .venv/Scripts/activate        # Windows (Git Bash); use .venv/bin/activate on macOS/Linux
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000. Health check: `/api/health`.

## Checks

```bash
pytest
python scripts/preflight.py
```

## Licence

MIT
