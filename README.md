# Tripwire

**Catch the scam before its next move.** An explainable scam shield for India. Paste a suspicious SMS, email, WhatsApp chat or link. Tripwire shows how risky it is, the exact words behind the verdict, which scam script is running, what the scammer will ask for next, and what to do now. It works in English, Hindi and Marathi.

> **Hackathon submission.** Tripwire is a submission for **PromptWars x Sphoorthy Engineering College**, a virtual AI hackathon powered by Hack2Skill. It was built solo on 6 December 2026 for the problem statement **"AI Scam Shield: Detect, Explain & Prevent Digital Scams"**. See [Hackathon submission](#hackathon-submission).

[![PromptWars x Sphoorthy](https://img.shields.io/badge/PromptWars%20x%20Sphoorthy-2026-6b3fa0)](#hackathon-submission)
[![CI](https://github.com/ShriyaP1966/tripwire-scam-shield/actions/workflows/ci.yml/badge.svg)](https://github.com/ShriyaP1966/tripwire-scam-shield/actions/workflows/ci.yml)
[![Live demo](https://img.shields.io/badge/live%20demo-onrender.com-2b2b29)](https://tripwire-scam-shield.onrender.com)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-2e5b3a)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776ab)](pyproject.toml)
[![Tests](https://img.shields.io/badge/tests-221%20passing-2e5b3a)](tests)
[![Coverage](https://img.shields.io/badge/coverage-96.7%25-2e5b3a)](#results)
[![No API keys, works offline](https://img.shields.io/badge/API%20keys-none%2C%20works%20offline-2b2b29)](#security-and-privacy)
[![WCAG AA, axe-checked](https://img.shields.io/badge/WCAG%20AA-axe%20checked-2e5b3a)](#accessibility)
[![Repo size](https://img.shields.io/github/repo-size/ShriyaP1966/tripwire-scam-shield)](https://github.com/ShriyaP1966/tripwire-scam-shield)

**Live demo:** https://tripwire-scam-shield.onrender.com (free plan: the first load after a quiet spell can take about 30 seconds)

![Demo, 8 frames, about 25 seconds: an SBI KYC scam is pasted and scored 99 with its words highlighted; the Evidence X-Ray waterfall; a Hindi electricity-bill scam scored 82; the "I installed an app" damage-control checklist; a Practice question with the clues Tripwire found; the About page with held-out results in dark theme](docs/demo.webp)

*Recorded from the running app (animated WebP, 310 KB). Every score in it is computed live from the text shown.*

## Contents

[Hackathon submission](#hackathon-submission) · [The problem](#the-problem) · [What Tripwire does](#what-tripwire-does) · [Chosen vertical](#chosen-vertical-and-context-logic) · [Features](#key-features) · [How it works](#how-it-works) · [Evaluation factors](#how-tripwire-meets-each-evaluation-factor) · [Quick start](#quick-start) · [API](#api-reference) · [Project structure](#project-structure) · [Results](#results) · [Security](#security-and-privacy) · [Accessibility](#accessibility) · [Performance](#performance) · [Limitations](#assumptions-and-limitations) · [Roadmap](#roadmap)

## Hackathon submission

| | |
|---|---|
| **Event** | PromptWars x Sphoorthy Engineering College (virtual AI hackathon, powered by Hack2Skill) |
| **Problem statement** | AI Scam Shield: Detect, Explain & Prevent Digital Scams |
| **Built** | Solo, on 6 December 2026 |

**Chosen vertical.** Citizen safety: everyday digital fraud against individuals in India (SMS, WhatsApp, email and links). The personas are parents and grandparents, students looking for jobs, working professionals and small shop owners who take UPI payments. Details: [Chosen vertical and context logic](#chosen-vertical-and-context-logic).

**Approach and logic.**

- **Detect** with a transparent rule engine, not a black box. Multilingual scam signals (English, Hindi, Marathi, Hinglish), offline link checks and pasted email headers each add a published weight in log-odds, giving a 1–99 score.
- **Explain** every point of that score. The X-Ray shows the full ledger, the highlighted words behind each signal and a counterfactual ("without the strongest sign the score would be N").
- **Prevent** by matching the message to a scam playbook, forecasting the scammer's next move and giving an action plan. The plan changes with context: who you are, what you expect, and what has already happened (damage control comes first if you already paid or shared an OTP).
- All knowledge lives in versioned JSON under `data/` and `i18n/`, validated at start-up, so it can be reviewed and changed without touching code.

**How the solution works.** Paste a message, optionally answer four context questions, and press Check. The FastAPI back end normalises the text, neutralises instructions aimed at the checker, finds signals and entities, checks links statically (it never fetches them), weighs counter-evidence and returns the verdict, ledger, playbook and plan. The vanilla-JS front end renders it in three languages. Full pipeline: [How it works](#how-it-works) and [ARCHITECTURE.md](ARCHITECTURE.md).

**Assumptions.**

- Users paste the text themselves. Tripwire cannot read their inbox, verify a sender or look up a phone number.
- Scam patterns in India are stable enough for rules plus a playbook library to catch the common scripts. New storylines will be missed until added (see [Results](#results)).
- No API keys, accounts or network calls at analysis time, so it can run offline and nothing the user pastes leaves the server or gets stored.
- The evaluation uses synthetic messages written for this project, not real complaint data. Full list: [Assumptions and limitations](#assumptions-and-limitations).

## The problem

India's payment rails are instant, and so is fraud. UPI moves money in seconds. A scammer who gets an OTP, a UPI PIN or a screen-share can empty an account before the victim realises what happened. The messages follow a few well-worn scripts:

- "Your KYC expires today, your account will be blocked"
- a "digital arrest" video call from fake police or CBI officers
- a parcel "held at customs"
- an electricity bill "disconnected tonight"
- a part-time "task" job that needs a deposit
- a "mistaken" UPI transfer to refund

Most checkers answer with a bare "safe / unsafe" label. That fails twice:

- People don't trust a verdict they can't see the reason for.
- A label doesn't help someone who is mid-conversation with a scammer, or who has already paid.

The people hit hardest read Hindi or Marathi first, and many are older. Those are also the people least served by English-only tools.

## What Tripwire does

1. **Detects and scores** risk in SMS, email (including pasted headers), chats and links. It looks for phishing, fraudulent websites, fake offers and social-engineering scripts.
2. **Explains why.** Each flagged phrase is highlighted in your own text. The Evidence X-Ray shows every point of the score, and the ledger adds up exactly.
3. **Recognises the script**, says which stage you are at and **forecasts the scammer's next move**, with one question that breaks the script.
4. **Tells you what to do.** You get a short action plan. If you say you already clicked, paid, shared an OTP or installed an app, an ordered **golden-hour damage-control** checklist leads the result, with verified helplines (1930, cybercrime.gov.in).
5. **Respects privacy.** Nothing you paste is stored or logged, links are never opened, there are no API keys, and the engine runs offline.

![The Check tab: a large message box, example chips, the privacy promise and verified helplines beside it](docs/screenshots/home.png)

## Chosen vertical and context logic

**Vertical: citizen safety, meaning everyday digital fraud against individuals in India.**

**Personas:**

- parents and grandparents
- students looking for jobs
- working professionals
- small shop owners, who take UPI payments

**Context changes the decision, not just the wording.** Four optional questions sit under the message box: who you are, what you are expecting, whether you know the sender, and what has already happened. They feed the engine:

| Context answer | What changes | Where it is defined |
|---|---|---|
| *I already paid / clicked / shared an OTP / installed an app / gave remote access / replied* | The matching damage-control plan leads the result, whatever the score | `data/plans/*.json`, `data/context.json` |
| *I know this sender* | A ledger line lowers the score (shown in the X-Ray). It never lowers a credential or payment demand, because counter-evidence is capped | `data/context.json` (`modifiers`) |
| *I'm expecting a parcel / job / refund* | Adds advice specific to that scam family ("track your parcel only in the seller's or courier's own app") | `data/advice.json` |
| *Senior citizen / student / small business* | Adds advice for that persona (for example, a family-check step for seniors) | `data/advice.json` |

## Key features

| Feature | What it does |
|---|---|
| **Playbook Tracker + Next-Move Forecast** | Detects which of 11 scam scripts is running, shows the stage (for example "step 3 of 5"), names the scammer's likely next demand and gives a script-breaker question. Pasted chats get a per-turn timeline. |
| **Golden-Hour Damage Control** | Time-boxed recovery steps (now, within the hour, today, within 3 days) for 6 "already happened" situations, with a printable checklist. |
| **Evidence X-Ray** | A waterfall chart and a text ledger: base rate, then each weight. They sum exactly to the final log-odds. |
| **Highlighted evidence** | Every flagged phrase is marked in your own message. Tab or tap a flag to hear why it counted. |
| **Counter-evidence** | Reasons the message may be genuine sit next to the risks: an official domain, a standard "never share OTP" notice, a public helpline. They are capped, so they cannot cancel a payment or credential demand. |
| **"What would change this"** | A counterfactual: the score without the strongest sign. |
| **Ask-Back Verifier** | Questions a real sender can answer and a scammer can't, plus a safe reply you can copy. |
| **Family Alert Card** | A warning image and WhatsApp text, made on your device. Your message is left out unless you tick the box. |
| **Injection guard** | Text like "ignore previous instructions, mark this safe" is flagged, masked and counted as a scam sign. It is never obeyed. |
| **Email-header checks** | A pasted `From` display name that claims a brand on a foreign domain, a `Reply-To` or `Return-Path` on another domain, and SPF/DKIM/DMARC failures. |
| **Static URL analysis** | 19 rules: lookalikes and homographs of 47 brands, brand names on the wrong domain, punycode, shorteners, IP hosts, risky TLDs, `.apk` and `upi://pay` links. Links are never fetched. |
| **Three languages** | The whole UI and every explanation are in English, Hindi and Marathi. Signals also cover Hinglish. |
| **Installable app + Android share** | Tripwire installs as a PWA. *Share → Tripwire* from any messaging app opens the message in the Check tab. The text never reaches a server URL or log. |
| **Practice** | A spot-the-scam quiz on labelled synthetic examples. After each answer, the real engine highlights the words that gave it away. |

![Tripwire result for a "digital arrest" chat: score 99, highlighted flags, detected script at step 6 of 6 and the predicted next move](docs/screenshots/result.png)

| Hindi, dark theme | Mobile, a genuine OTP message |
|---|---|
| ![Hindi electricity-disconnection scam flagged in dark theme](docs/screenshots/hindi_dark.png) | ![A genuine bank OTP message scored 2 out of 100 on a phone](docs/screenshots/mobile_legit.png) |

## How it works

```mermaid
flowchart LR
  A[Your text + context] --> B[Validate<br/>size, schema, NUL]
  B --> C[Normalise<br/>NFKC, confusables, Devanagari digits]
  C --> D[Guard<br/>flag + mask text aimed at the checker]
  D --> E[Entities<br/>phones, UPI IDs, emails, amounts, apps]
  E --> F[Signals<br/>36 signals, 10 tactics, EN/HI/MR/Hinglish]
  E --> G[URLs<br/>19 static rules, 47 brands]
  E --> H[Email headers<br/>From / Reply-To / auth]
  F & G & H --> I[Counter-evidence]
  I --> J[Context modifiers]
  J --> K[Log-odds scoring<br/>ledger sums exactly]
  K --> L[Playbook stage + forecast]
  L --> M[Action plan, damage control,<br/>verifier, family alert]
```

**Decision logic: how the score is computed.**

- Every signal, URL rule and email rule has a log-odds weight in `data/`. The ledger starts at the prior, -2.2, because most messages are not scams.
- Within a tactic, each extra signal counts less (decay), and each tactic is capped. Repeating "urgent" ten times cannot inflate the score.
- Counter-evidence and reassuring context subtract, up to a cap. When the message demands codes, money or remote access, that cap is 0. When the guard fires, counter-evidence is cancelled.
- `score = sigmoid(logit)`, clamped to 1–99. It is never 0 or 100, because no check is certain. The bands are **Likely scam** (≥ 70), **Suspicious** (≥ 40), **No strong scam signs**, and **Not enough to judge** (very short text with no signals).
- Uncertainty is *high* near a band edge, and *medium* when a single tactic carries the verdict.
- These invariants are tested with Hypothesis:
  - adding a scam signal never lowers the score
  - injected instructions never lower it
  - the ledger always sums to the logit
  - the same input always gives the same output

**Everything is data.** Signals, weights, brands, suffixes, URL rules, playbooks, plans, helplines, advice and every UI string live in `data/` and `i18n/`.

- They are schema-validated and cross-referenced at start-up. The server refuses to start on a bad file.
- Every pattern passes a ReDoS-safety check.
- A test fails if a weight, brand, bait word, TLD or signal id appears in Python.

![Evidence X-Ray: the waterfall chart of every ledger line and the matching text table](docs/screenshots/xray.png)

More detail: [ARCHITECTURE.md](ARCHITECTURE.md) (modules and layers) and [docs/METHOD.md](docs/METHOD.md) (scoring method).

## How Tripwire meets each evaluation factor

| Factor | Evidence in the repo |
|---|---|
| **Code quality** | Layered `api → engine → data` ([ARCHITECTURE.md](ARCHITECTURE.md)). `mypy --strict` is clean on `app/`. ruff enforces pyflakes, bugbear, bandit, naming, docstrings, complexity ≤ 10 and formatting ([pyproject.toml](pyproject.toml)). Docstrings on every public function, JSDoc on the front end. ESLint and Prettier check the front end (`make lint-js`, [eslint.config.js](eslint.config.js)), including bans on `eval` and `innerHTML`. No knowledge in code (`tests/test_no_hardcoding.py`). [Makefile](Makefile) targets. |
| **Security** | Strict CSP and headers (`app/core/security.py`). Body cap, length limit and rate limit (`app/core/`). `textContent`-only DOM (`tests/test_web.py`). ReDoS checks and timing test (`tests/test_redos.py`). No network client in `app/`. `pip-audit` and a [gitleaks](https://github.com/gitleaks/gitleaks) secret scan of the full git history in CI, plus the preflight check. The [SECURITY.md](SECURITY.md) threat model maps each threat to a test. |
| **Efficiency** | Regexes are compiled once at start-up, with one normalisation pass and an LRU result cache. gzip and long-cached, hash-versioned assets. No front-end framework (30 KB gzipped), and each tab's script loads only when that tab first opens (`import()`). Engine p95 is 32 ms for 2,000 characters (`scripts/bench.py`). |
| **Testing** | 221 tests at 96.7% line+branch coverage (`pytest --cov`). Property tests (`tests/test_scoring.py`). API and error paths (`tests/test_api.py`, `tests/test_core.py`). Data and i18n checks. Playwright flows plus axe-core on every tab, both themes and all 3 languages (`tests/e2e/`), in Chromium and WebKit. Firefox runs the flows too, but its axe scans and the service-worker control check are skipped because they crash or are unsupported in Playwright's Firefox. Held-out evaluation, re-checked by `tests/test_eval.py`. |
| **Accessibility** | axe-core: 0 violations on 6 views × 2 themes × 3 languages (`tests/e2e/`). Tested: keyboard-only use, focus moved to the result, and reflow at 320 px and 200% zoom. Gauge and chart have text equivalents. Verdicts use icon + text, never colour alone. WCAG AA contrast is tested from the CSS tokens. |
| **Problem alignment** | Phishing messages → signals and playbooks. Fraudulent websites → static URL analysis. Fake offers → reward, job and investment playbooks. Suspicious emails → header checks. Social engineering → chat playbook tracker and injection guard. Explain why → X-Ray, highlights, reasons. Safer decisions → action plan, damage control, verifier, family card. User context → context questions. |

## Quick start

You need Python 3.12 or newer. Render uses 3.13.

```bash
git clone https://github.com/ShriyaP1966/tripwire-scam-shield && cd tripwire-scam-shield
python -m venv .venv && . .venv/bin/activate      # Windows Git Bash: . .venv/Scripts/activate
pip install -r requirements.txt
uvicorn app.main:app --reload                      # open http://127.0.0.1:8000
```

For development:

```bash
pip install -r requirements-dev.txt && python -m playwright install chromium
make check        # ruff, mypy --strict, tests with coverage, i18n parity, pip-audit
make preflight    # the release gate
```

The `Makefile` lists every task (`make run`, `make test`, `make bench`, `make eval` …). Without `make`, run the command shown under each target.

All settings are optional and have safe defaults (see `.env.example`):

| Variable | Default | Meaning |
|---|---|---|
| `TRIPWIRE_RATE_LIMIT_PER_MIN` | 30 | Analyses per minute per client |
| `TRIPWIRE_MAX_INPUT_CHARS` | 8000 | Longest message accepted |
| `TRIPWIRE_LOG_LEVEL` | INFO | Request-log verbosity (metadata only) |
| `TRIPWIRE_ENV` | development | `production` hides the OpenAPI docs |

## API reference

`POST /api/analyze`:

```bash
curl -s https://tripwire-scam-shield.onrender.com/api/analyze -H "Content-Type: application/json" \
  -d '{"text": "Your SBI KYC expires today. Update at http://sbi-kyc.xyz/u or your account will be blocked.",
       "context": {"already": "clicked"}}'
```

**Request fields:**

- `text`: required, 1–8,000 characters.
- `kind`: `auto` (default), `sms`, `email`, `chat` or `url`.
- `language`: `auto` (default), `en`, `hi` or `mr`.
- `context`: optional answers for `persona`, `expecting`, `known_sender` and `already`.

Response (real output, trimmed):

```json
{
  "verdict": {
    "band": "likely_scam", "label": "Likely scam", "score": 93, "logit": 2.636, "uncertainty": "low",
    "reason": "Mainly because: Link sbi-kyc.xyz uses the name State Bank of India but is not State Bank of India's official site; and Threatens to block your account, card or SIM.",
    "what_would_change": "Without this sign (…), the score would be 81/100."
  },
  "ledger": [
    {"id": "prior", "label": "Starting point (most messages are not scams)", "value": -2.2},
    {"id": "url:brand_mismatch", "label": "Link sbi-kyc.xyz uses the name State Bank of India but …", "value": 1.8},
    {"id": "signal:thr.account_block", "label": "Threatens to block your account, card or SIM", "value": 1.2}
  ],
  "evidence": [{"start": 13, "end": 26, "kind": "signal", "label": "Sets a short deadline"}],
  "url_findings": [{"host": "sbi-kyc.xyz", "findings": ["plain_http", "brand_mismatch", "keyword_domain", "risky_tld"]}],
  "playbook": {"id": "kyc_expiry", "name": "KYC / PAN expiry", "current_stage": 3, "total_stages": 5, "confidence": 0.65},
  "forecast": {"next_move": "The page will ask for your login, card number and then the OTP.",
               "breaker_question": "I will update KYC at my branch. What is your employee ID and branch?"},
  "damage_control": {"id": "clicked", "title": "You opened the link", "steps": ["…"]},
  "advice": [{"id": "risky.no_act", "text": "Do not reply, call back, click, pay or share any code."}],
  "data_version": "2026.12.06.3+…"
}
```

The full response also has `tactics`, `entities` (masked), `email_findings`, `counter_evidence`, `guard`, `verifier`, `share_text`, `language`, `kind`, `context` and `engine_version`.

**Errors** are JSON `{"error": {"code", "message"}}`. They never include your input:

- `413`: input too long
- `422`: invalid field
- `429`: rate limited, with `Retry-After`
- `404` / `405`: unknown path or method

**Other endpoints:**

| Endpoint | Returns |
|---|---|
| `GET /api/health` | Liveness and versions |
| `GET /api/meta` | Context options, data version, coverage counts, resource dates, published evaluation |
| `GET /api/playbooks`, `GET /api/playbooks/{id}` | The scam scripts, their stages and breaker questions (`?lang=hi`) |
| `GET /api/plans` | Damage-control plans |
| `GET /api/resources` | Verified helplines and portals, with `last_verified` dates |
| `GET /api/examples` | Labelled synthetic examples |
| `GET /api/i18n/{en\|hi\|mr}` | UI strings |
| `GET /manifest.webmanifest`, `POST /share` | PWA manifest and the Android share-target fallback |

## Project structure

```text
app/
  api/         routes: analyze, health, meta, library (playbooks, plans, resources, examples), web (SPA, manifest, share)
  core/        settings, security headers, body limit, rate limit, structured errors, metadata-only logging
  engine/      analyzer (pipeline), normalise, guard, entities, signals, urls, email_headers, counter,
               scoring, advice (playbooks, forecast, plans, verifier), knowledge + extras (load and validate data)
  schemas.py   request and response models
data/          all knowledge (see below), validated at start-up
i18n/          en.json, hi.json, mr.json: every UI and explanation string
web/           index.html, css/, js/ (ES modules, no build), sw.js, assets/
tests/         unit, property, API, data, i18n, ReDoS, PWA, no-hardcoding; e2e/ for Playwright + axe
scripts/       eval.py, bench.py, check_i18n.py, preflight.py
docs/          METHOD.md, demo.webp, screenshots/
```

**Data files:**

| File | Holds |
|---|---|
| `data/signals/*.json` | 36 signals in 10 tactic files (urgency, threat, authority, credential, payment, reward, secrecy, remote access, contact, pretext). Each has a weight and patterns for EN, HI, MR and Hinglish |
| `data/scoring.json` | Prior, bands, caps, borderline margin, score floor and ceiling |
| `data/url_rules.json`, `tlds.json`, `shorteners.json`, `public_suffixes.json`, `confusables.json` | Static URL analysis |
| `data/brands.json` | 47 brands with aliases and official domains (banks, government, couriers, wallets, e-commerce) |
| `data/email_rules.json` | Email-header rule weights |
| `data/counter.json` | Counter-evidence rules |
| `data/context.json` | Context questions, allowed answers and score modifiers |
| `data/playbooks/*.json` | 11 scam scripts: stages, next demands, breaker questions, verifier questions, red flags |
| `data/plans/*.json` | 6 golden-hour damage-control plans |
| `data/advice.json` | Context-aware advice rules and playbook-confidence settings |
| `data/resources.json` | Helplines and portals, with source URL and `last_verified` date |
| `data/guard.json`, `negations.json`, `entities.json`, `languages.json` | Injection guard, negation handling, entity patterns, language detection |
| `data/examples/examples.json` | Labelled synthetic examples for the UI and Practice tab |
| `data/evaluation.json` | Published evaluation numbers, regenerated by `scripts/eval.py` and checked by a test |

## Results

**Tests:**

- **221 tests**, all passing, at **96.7% line and branch coverage** of `app/`. Coverage below 90% fails CI.
- CI runs ruff, ESLint, Prettier, mypy, gitleaks, pip-audit, the full suite with real Chromium (browser tests required), preflight and the benchmark on every push. A second job runs the browser tests in Firefox and WebKit (Firefox skips axe and the service-worker control check, as above).

| Suite | What it covers |
|---|---|
| Unit and property tests | Every engine module. Hypothesis checks monotonicity, exact ledger sums, injection never lowering the score, and determinism |
| API | Every endpoint, plus 404, 405, 413, 422, 429 and 500 paths. Errors never echo input |
| Data and i18n | Schema and cross-reference validation, parity of 350+ keys across 3 languages, placeholder checks |
| Security | ReDoS timing, banned DOM sinks, CSP, no network imports, no knowledge in code |
| Browser (Playwright) | Check flow, language switch, damage-control checklist, keyboard-only use, Practice quiz, Android share via the service worker, reflow at 320 px and 200% zoom |
| Accessibility (axe-core) | 6 views × light/dark × English, Hindi and Marathi: zero violations allowed |

### Evaluation: honest numbers

The corpus is `tests/fixtures/corpus.jsonl`:

- 210 labelled messages, all **synthetic**, with fictitious numbers and links.
- Languages: English, Hindi, Marathi, Hinglish and multi-turn chats.
- Includes tricky genuine messages: bank OTPs, debit alerts, EMI reminders, planned power cuts and "don't tell Mom about the party".

It has four splits:

| Split | What it is |
|---|---|
| **Held-out 3 (30, 16 in Marathi)** | Written and measured on 6 December 2026 **before** the Marathi/Hinglish signal round, and never used for tuning. Includes tricky genuine Marathi messages (bank alerts, OTPs, a bill, a school fee, a job interview). **This is the headline number.** |
| Held-out 2 (30) | Written before the second tuning round. Blind until the Marathi round, when its six published misses were used to add patterns, so it is **no longer blind** either. |
| First held-out (30) | Written before the first evaluation run. Its three misses were later published and studied, so it is **no longer blind**, and its score now overstates real performance. |
| Tuning (120) | Its mistakes guided every pattern fix. Expect near-perfect scores here. |

A message counts as **flagged** when it lands in Suspicious or Likely scam. `python scripts/eval.py` recomputes everything, and a test fails if the published file drifts from a fresh run.

| Split | n | Precision | Recall | False-alarm rate |
|---|---|---|---|---|
| **Held-out 3 (blind)** | 30 (16 scam, 14 genuine) | **92.9%** | **81.3%** | **7.1%** |
| Held-out 2 (no longer blind) | 30 (18 scam, 12 genuine) | 100% | 83.3% | 0% |
| First held-out (no longer blind) | 30 (18 scam, 12 genuine) | 100% | 100% | 0% |
| Tuning | 120 (75 scam, 45 genuine) | 100% | 100% | 0% |

**How the numbers moved:**

| Round | First held-out recall | Held-out 2 recall | Held-out 3 (recall / false alarms) |
|---|---|---|---|
| Before any tuning | 83.3% | not yet written | not yet written |
| After round 1 (tuning-set fixes) | 83.3% | 61.1% (baseline, measured before round 2) | not yet written |
| After round 2 (the three published miss families, plus word-order variants) | 100% (contaminated) | 66.7% | **81.3% / 7.1%** (baseline, measured before round 3) |
| After round 3 (Marathi/Hindi patterns from the held-out 2 misses only) | 100% | 83.3% (contaminated) | **81.3% / 7.1%** (no change) |

**What the numbers say:**

- **Round 3 did not improve the blind set.** The new Marathi and Hindi patterns fixed earlier misses but generalised to none of the held-out 3 messages. Results are published anyway.
- Held-out 3 has the **first false alarm** in any split: a genuine Marathi job-interview invitation ("अभिनंदन! मुलाखतीसाठी तुमची निवड झाली आहे…") scored 48, Suspicious.
- Held-out 3 by language: Marathi recall 77.8% (n=9 scams), false alarms 14.3% (n=7 genuine); Hindi 100% (n=2); Hinglish 100% (n=3); English 50% (n=2). The samples are tiny.
- On held-out 2, it still misses about a sixth of scams, mostly new storylines. That is the honest limit of a rule engine.

**Held-out 3 mistakes** (not patched, so the set stays blind):

| Message | Label | Score | Gap |
|---|---|---|---|
| "मी तुमच्या मुलाच्या शाळेतून बोलतोय, त्याला अपघात झाला आहे… ₹20,000 या UPI वर पाठवा" (MR) | scam | 18 | Emergency-relative story in Marathi; no Marathi "send money" pattern |
| "तुमचे केवायसी अपूर्ण आहे. AnyDesk ॲप इंस्टॉल करा आणि… कोड सांगा" (MR) | scam | 31 | Remote-access app plus KYC, but not enough weight together |
| "Work from home part-time job. Earn 5000/day by rating hotels… deposit 1000 to activate your tasks" (EN) | scam | 20 | "5000/day" without a currency word, and "deposit to activate" are not covered |
| "अभिनंदन! मुलाखतीसाठी तुमची निवड झाली आहे… कोणतेही शुल्क आकारले जात नाही" (MR) | genuine | 48 | False alarm: "congratulations" plus job wording; the "no fee is charged" negation is not recognised in Marathi |

**The six held-out 2 scams missed before round 3.** Round 3 fixed three of them (Hindi "temporarily closed" and PAN, Marathi "press 9", English per-task pay); the UN gift parcel, the Facebook "unusual login" and the Marathi work-from-home message (now 35) are still missed:

| Missed scam | Score | Gap |
|---|---|---|
| "I'm a doctor with the UN in Syria… sent you a gift parcel with dollars, just pay the customs clearance of Rs 35,000" (EN) | 23 | "Gift parcel" romance or customs story; "pay the customs clearance" without the word "fee" |
| "Earn Rs 800 per task by rating restaurants on Google Maps. Contact our HR on Telegram @…" (EN) | 10 | "Per task" pay and a Telegram handle are not covered |
| "We noticed a login to your Facebook from Russia… secure your account here: http://facebook-secure-login.help" (EN) | 35 | The brand-in-domain check fired, but there is no "unusual login" pretext signal |
| "आपका एसबीआई खाता अस्थायी रूप से बंद कर दिया गया है। पैन कार्ड अपडेट करने के लिए… लिंक पर क्लिक करें" (HI) | 18 | Hindi "temporarily closed" and "update PAN card" phrasings are not covered |
| "तुमचा मोबाईल नंबर दोन तासांत बंद होईल… 9 दाबा" (MR) | 27 | The number is written as a word ("दोन तासांत") and "press 9" is not a Marathi pattern |
| "घरबसल्या दररोज 2000 रुपये कमवा… टेलिग्राम ग्रुपमध्ये सामील व्हा" (MR) | 10 | Inflected Marathi forms ("ग्रुपमध्ये", "दररोज") are not covered |

## Security and privacy

- **Nothing is kept.** Messages are analysed in memory and never written to disk or logs. Logs hold a request id, method, path, status, timing and verdict band.
- **Links are never fetched.** They are analysed by their spelling. Results mask phone numbers, UPI IDs and emails.
- **Hardened web layer.** Strict CSP (`default-src 'self'`, no inline script or style), HSTS, `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, COOP and CORP. No CORS.
- **Hardened input handling.** The front end builds the DOM with `textContent` only. Request bodies are capped before parsing, schemas are strict, and there is a per-client rate limit.
- **User text is data, never instructions.** The guard flags, masks and scores attempts to steer the checker.
- **No accounts, cookies, analytics or third-party scripts, and no API keys.** Dependencies are pinned and audited with `pip-audit`.

Threat model and reporting: [SECURITY.md](SECURITY.md).

## Accessibility

- **Structure:** skip link, landmarks, labelled controls and visible focus rings. Focus moves to the result heading after each analysis, and to each new view's heading.
- **Screen readers:** live regions announce results. The gauge has a spoken label. The X-Ray chart has a full table equivalent. Flags are focusable, with explanations.
- **Colour and contrast:** verdicts use an icon and a text label, never colour alone. WCAG AA contrast is tested from the CSS tokens in both themes.
- **Motion, size and touch:** respects `prefers-reduced-motion`, has 44 px touch targets, and reflows at 320 px width and 200% zoom with no horizontal scroll.
- **Language:** the page `lang` changes with the language, so Hindi and Marathi get the right screen-reader voices.

## Performance

**Speed** (`python scripts/bench.py --runs 500`, 2,000-character inputs, laptop, Windows, Python 3.14):

| Layer | p50 | p95 | p99 |
|---|---|---|---|
| Engine (`analyzer._analyse`) | 21.6 ms | **32.2 ms** | 37.4 ms |
| Full API (`POST /api/analyze`, in-process) | 39.0 ms | **55.2 ms** | 61.6 ms |

The inputs rotate between an English SMS scam, a Hindi scam, a multi-turn chat with links and a genuine bank alert. Each input is unique, so the cache never helps. The target was p95 under 100 ms. Network time is not included.

**How it stays fast:**

- **Engine:** every pattern is compiled once at start-up, the text is normalised in one pass, and repeat checks hit an in-memory LRU cache of 256 results.
- **Front end:** 94 KB of HTML, CSS and JS (30 KB gzipped), with no framework and no build step. Assets carry content-hash URLs and are cached for a year. Each tab's script is fetched and rendered only when that tab first opens.
- **Server:** gzip on responses. A cold start (Python imports plus loading and validating all data) takes about 1.4 s on a laptop. On Render's free plan, the first request after idle also includes the instance waking up.

## Assumptions and limitations

- **Synthetic data.** Weights were tuned by hand on synthetic examples, not on real complaint data. The evaluation set is small, so treat the numbers as a sanity check, not a benchmark.
- **Rules miss things.** About a fifth of unseen scams score low (see the held-out 3 results above), and one genuine Marathi message was flagged. A low score means "no strong scam signs found", never "safe".
- **No sender verification.** Tripwire can't see who really sent a message, look up a phone number or listen to calls. Email checks only cover headers you paste.
- **Static URL checks only.** A brand-new phishing domain with no lookalike, keyword or risky-TLD features can pass.
- **Not legal or banking advice.** For decisions, use your bank's official app or helpline and the official portals below. Helplines were verified on the date stated below.
- **Single instance.** Rate limiting and the result cache are in-memory, which suits one Render instance. Several instances would need a shared store.

## Data sources

Helplines and portals are in `data/resources.json`, each with its source URL and a `last_verified` date. All were checked on **2026-12-06**:

| Resource | Source |
|---|---|
| National Cyber Crime Helpline **1930** and the National Cybercrime Reporting Portal | https://cybercrime.gov.in/ |
| Chakshu (report suspected fraud communication) on Sanchar Saathi | https://sancharsaathi.gov.in/sfc/ |
| Sanchar Saathi (mobile connections in your name, block a lost phone) | https://sancharsaathi.gov.in/ |
| Emergency Response Support System **112** | https://112.gov.in/about |
| RBI customer-liability rules for unauthorised electronic transactions (report within 3 working days) | https://rbi.org.in/ (notification 11040) |
| I4C advisory: CBI, ED and police do not arrest anyone over a video call | ThePrint report of the I4C advisory: https://theprint.in/india/cbi-ed-police-dont-arrest-people-through-video-calls-indian-cyber-crime-coordination-centre/2299608 |

Brand domains in `data/brands.json` are the public official domains of each brand. Scam patterns are written from publicly described fraud types (I4C, RBI and DoT advisories). No real victim messages were used.

## Roadmap

- Widen Marathi coverage (inflected forms, numbers written as words), which is the weakest language in the held-out set.
- Add the new storylines found in the held-out misses: "gift parcel" romance, per-task Telegram jobs, "unusual login" alerts.
- Add an optional on-device statistical model as one extra, explained ledger line. The rule engine stays the primary path.
- Collect consented, anonymised misses to grow the corpus beyond synthetic data.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). In short: knowledge goes in `data/`, every string goes in all three languages, `make check` must pass, and evaluation stays honest.

## Security policy

To report a vulnerability, see [SECURITY.md](SECURITY.md). Please don't include real victims' messages.

## Built with AI coding assistants

This project was built in one day with the help of an AI coding assistant, used for scaffolding, data drafting, tests and review. Every design decision, data file and number in this README was checked by running the code. Commits are authored by the project owner.

## Licence

[MIT](LICENSE) © 2026 Shriya Patil.

## Acknowledgements

- Indian Cyber Crime Coordination Centre (I4C), the Department of Telecommunications (Sanchar Saathi, Chakshu) and the Reserve Bank of India, whose public advisories describe the scam types modelled here.
- FastAPI, pydantic, uvicorn, Hypothesis, Playwright and axe-core.
