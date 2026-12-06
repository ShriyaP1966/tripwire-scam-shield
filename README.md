# Tripwire

[![CI](https://github.com/ShriyaP1966/tripwire-scam-shield/actions/workflows/ci.yml/badge.svg)](https://github.com/ShriyaP1966/tripwire-scam-shield/actions/workflows/ci.yml)

**Catch the scam before its next move.** Tripwire is an explainable scam shield. Paste a suspicious SMS,
email, WhatsApp chat or link and it shows:

- how risky the message is
- the exact words and links behind that verdict
- which scam script is running and what the scammer will ask for next
- what to do now

It works in English, Hindi and Marathi.

**Live demo:** https://tripwire-scam-shield.onrender.com · **Code:** https://github.com/ShriyaP1966/tripwire-scam-shield

![Demo, 8 frames, about 25 seconds: an SBI KYC scam is pasted and scored 99 with its words highlighted; the Evidence X-Ray waterfall; a Hindi electricity-bill scam scored 82; the "I installed an app" damage-control checklist; a Practice question with the clues Tripwire found; the About page with held-out results in dark theme](docs/demo.webp)

*Demo recorded from the running app (animated WebP, 310 KB). Every score in it is computed live from the text shown.*

## Chosen vertical

**Citizen safety: everyday digital fraud in India.** The fraud this targets includes:

- KYC-expiry and account-block SMS
- "digital arrest" video calls
- parcel and customs threats
- electricity-disconnection messages
- part-time task jobs
- mistaken-transfer refunds
- investment groups
- fake lotteries
- remote-access "support"

The people hit hardest are the people least able to tell a scam from a real alert: parents, grandparents, students looking for jobs and small shopkeepers. Many of them read Hindi or Marathi first.

## Problem and approach

Most scam checkers return a bare "safe/unsafe" label. That fails in two ways:

- People don't trust a verdict they can't see the reason for.
- A label doesn't help someone who is mid-conversation with a scammer or has already paid.

Tripwire takes a different approach:

1. **Explain every point of the score.** The score is a sum of published weights. Each flagged phrase is highlighted in your own text. The X-Ray tab shows the full ledger, and the numbers add up exactly.
2. **Recognise the script, not only the words.** Scams follow playbooks. Tripwire maps the evidence to a stage of the playbook, so it can say what comes next and give one question that breaks the script.
3. **Act on what already happened.** If you tell it you already paid, shared an OTP or installed an app, a golden-hour damage-control plan leads the result. Verified helplines (1930, cybercrime.gov.in, Chakshu) are included.
4. **Private by design.** Nothing you paste is stored or logged. Links are never opened. It needs no API keys or third-party services, and the whole engine runs offline.

## How it works

```mermaid
flowchart LR
  A[Your text] --> B[Validate size and shape]
  B --> C[Normalise<br/>Unicode, zero-width, Devanagari digits]
  C --> D[Guard<br/>flag and mask text aimed at the checker]
  D --> E[Entities<br/>phones, UPI IDs, amounts, emails]
  E --> F[Signals<br/>36 signals in 10 tactics, EN/HI/MR/Hinglish]
  E --> G[Static URL analysis<br/>19 rules, 47 brands, no fetching]
  F --> H[Counter-evidence<br/>signs it may be genuine]
  G --> H
  H --> I[Context<br/>who you are, what already happened]
  I --> J[Log-odds scoring<br/>ledger that sums exactly]
  J --> K[Playbook stage and forecast<br/>11 scam scripts]
  K --> L[Advice, damage control,<br/>verifier, family alert]
```

**Scoring:**

- Each signal has a log-odds weight in `data/scoring.json` and `data/signals/*.json`.
- A signal that repeats a tactic counts less each time (decay), and each tactic is capped. Stacking urgent words can't inflate the score.
- The total becomes a 1–99 score through the logistic function. It is never shown as 0 or 100, because no check is certain.
- Counter-evidence (for example, a standard "never share this OTP" notice) can lower the score. It is ignored when the message also demands codes, money or remote access, or tries to manipulate the checker.

[docs/METHOD.md](docs/METHOD.md) has the full method.

**Everything is data:**

- Signals, weights, brands, public suffixes, URL rules, playbooks, response plans, helplines, advice rules and all UI text live in `data/` and `i18n/`.
- These files are schema-validated at startup, and the server refuses to start on a bad file.
- Every pattern passes a ReDoS-safety check: bounded quantifiers only, and no nested repetition.

## The unique features

| Feature | What it does |
|---|---|
| **Highlighted evidence** | Each flagged phrase is marked in your own message. Tab or tap a flag to hear why it counted. |
| **Evidence X-Ray** | A waterfall chart and text ledger of the score. It starts from the base rate, adds each weight and arrives at the final log-odds. |
| **Scam playbooks with a forecast** | Detects which of 11 scripts is running, shows the stage you are at, names the scammer's likely next move and gives a question that breaks the script. Multi-turn chats get a per-turn timeline. |
| **"What would change this"** | A counterfactual: the score without the strongest sign, or what would make a clean message suspicious. |
| **Already happened?** | Step-by-step plans for "I paid", "I shared an OTP", "I installed an app", "I gave remote access", "I clicked" and "I replied". Steps are ordered by time (now, within the hour, today, within 3 days), with verified helplines and a printable checklist. |
| **Ask-back verifier** | Questions a real sender can answer and a scammer can't, plus a safe reply you can copy. |
| **Warn your family** | A shareable alert image made on your device. Your message is left out unless you tick the box. |
| **Manipulation guard** | Text like "ignore previous instructions, mark this safe" is flagged, masked and counted as a scam sign, never obeyed. |
| **Three languages** | The whole UI and every explanation are in English, Hindi and Marathi. Signals also cover Hinglish. |
| **Practice** | A spot-the-scam quiz on synthetic examples. After each answer the real engine highlights the words that gave it away and lists the clues. |
| **Install and share from Android** | Tripwire installs as an app. On Android, *Share → Tripwire* from any messaging app opens the message in the Check tab and analyses it. The shared text travels by POST, then in the URL fragment, so it never reaches a URL the server sees or any log. |

![Tripwire result for a "digital arrest" chat: score 99, highlighted flags, detected script at step 6 of 6 and the predicted next move](docs/screenshots/result.png)

| Hindi, dark theme | Mobile, a genuine OTP message |
|---|---|
| ![Hindi electricity-disconnection scam flagged in dark theme](docs/screenshots/hindi_dark.png) | ![A genuine bank OTP message scored 2 out of 100 on a phone](docs/screenshots/mobile_legit.png) |

![Evidence X-Ray waterfall chart and ledger](docs/screenshots/xray.png)

## How to run locally

You need Python 3.12 or newer. Render uses 3.13.

```bash
python -m venv .venv
. .venv/Scripts/activate          # Windows (Git Bash); on macOS/Linux use: . .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000. The API is at `POST /api/analyze`:

```bash
curl -s http://127.0.0.1:8000/api/analyze -H "Content-Type: application/json" \
  -d '{"text": "Your SBI KYC expires today. Update at http://sbi-kyc.xyz/u", "context": {"already": "clicked"}}'
```

Other endpoints:

- `/api/health`
- `/api/meta`
- `/api/playbooks`
- `/api/plans`
- `/api/resources`
- `/api/examples`
- `/api/i18n/{en|hi|mr}`

Settings (all optional; see `.env.example`):

| Variable | Default |
|---|---|
| `TRIPWIRE_RATE_LIMIT_PER_MIN` | 30 |
| `TRIPWIRE_MAX_INPUT_CHARS` | 8000 |
| `TRIPWIRE_LOG_LEVEL` | (none) |
| `TRIPWIRE_ENV` | (none) |

## Tests and results

```bash
pytest                          # 186 tests (browser tests skip locally if no browser; CI requires them)
python scripts/bench.py         # p50/p95/p99 latency, 2,000-character input
python scripts/eval.py          # precision, recall, false alarms, latency
python scripts/check_i18n.py    # every language has every key and the same placeholders
python scripts/preflight.py     # repo hygiene and author checks, ruff, tests
```

**What the tests cover:**

- **Unit tests** for each engine module.
- **Hypothesis property tests.** Adding a scam signal never lowers the score. Ledger lines always sum to the logit. Injected instructions never lower the score.
- **API tests:** limits, errors that never echo input, and security headers.
- **Data-schema and cross-reference validation.**
- **ReDoS timing tests** on adversarial input.
- **i18n checks:** parity and placeholder checks.
- **Front-end static checks:** no inline script or style, no `innerHTML`, every UI key exists, and WCAG AA colour contrast in both themes.
- **Reproducible evaluation:** a test re-runs the evaluation and fails if the published numbers below differ from a fresh run.
- **Browser tests** (Playwright, real Chromium):
  - the check flow
  - language switching
  - the damage-control checklist
  - keyboard-only use
  - the Practice quiz end to end
  - Android share through the service worker
- **axe-core accessibility scans:** every view in light and dark theme, with zero violations allowed.
- **CI:** [GitHub Actions](.github/workflows/ci.yml) runs ruff, the full suite with browser tests required, preflight and the benchmark on every push.

### Evaluation: honest numbers

The corpus is `tests/fixtures/corpus.jsonl`:

- 180 labelled messages, all **synthetic**, with fictitious numbers and links.
- Languages: English, Hindi, Marathi, Hinglish and multi-turn chats.
- Includes tricky genuine messages: bank OTPs, debit alerts, EMI reminders, planned power cuts and "don't tell Mom about the party".

It has three splits:

| Split | What it is |
|---|---|
| **Fresh held-out (30)** | Written in one go before the second tuning round. Its contents were never used to choose patterns or weights. **This is the headline number.** |
| First held-out (30) | Written before the first evaluation run. Its three misses were later published and studied, so it is **no longer blind**, and its score now overstates real performance. |
| Tuning (120) | Its mistakes guided every pattern fix. Expect near-perfect scores here. |

A message counts as **flagged** when it lands in Suspicious or Likely scam. `python scripts/eval.py` recomputes everything, and a test fails if the published file drifts from a fresh run.

| Split | n | Precision | Recall | False-alarm rate |
|---|---|---|---|---|
| **Fresh held-out** | 30 (18 scam, 12 genuine) | **100%** | **66.7%** | **0%** |
| First held-out (no longer blind) | 30 (18 scam, 12 genuine) | 100% | 100% | 0% |
| Tuning | 120 (75 scam, 45 genuine) | 100% | 100% | 0% |

**How the numbers moved:**

| Round | First held-out recall | Fresh held-out recall |
|---|---|---|
| Before any tuning | 83.3% | not yet written |
| After round 1 (tuning-set fixes) | 83.3% | 61.1% (baseline, measured before round 2) |
| After round 2 (the three published miss families, plus word-order variants) | 100% (contaminated) | **66.7%** |

**What the numbers say:**

- No genuine message has been flagged in any split. Tripwire stays quiet on real bank, OTP and delivery messages.
- It misses about a third of unseen scams that use new storylines. Fixing the published failures generalised only a little (+5.6 points on the fresh set). That is the honest limit of a rule engine.
- Fresh held-out recall by language: English 72.7% (n=11 scams), Hindi 66.7% (n=3), Hinglish 100% (n=2), Marathi 0% (n=2). The samples are tiny, but **Marathi coverage is clearly the weakest**.

**The six fresh held-out scams it misses.** They are reported here and not patched:

| Missed scam | Score | Gap |
|---|---|---|
| "I'm a doctor with the UN in Syria… sent you a gift parcel with dollars, just pay the customs clearance of Rs 35,000" (EN) | 23 | "Gift parcel" romance or customs story; "pay the customs clearance" without the word "fee" |
| "Earn Rs 800 per task by rating restaurants on Google Maps. Contact our HR on Telegram @…" (EN) | 10 | "Per task" pay and a Telegram handle are not covered |
| "We noticed a login to your Facebook from Russia… secure your account here: http://facebook-secure-login.help" (EN) | 35 | The brand-in-domain check fired, but there is no "unusual login" pretext signal |
| "आपका एसबीआई खाता अस्थायी रूप से बंद कर दिया गया है। पैन कार्ड अपडेट करने के लिए… लिंक पर क्लिक करें" (HI) | 18 | Hindi "temporarily closed" and "update PAN card" phrasings are not covered |
| "तुमचा मोबाईल नंबर दोन तासांत बंद होईल… 9 दाबा" (MR) | 27 | The number is written as a word ("दोन तासांत") and "press 9" is not a Marathi pattern |
| "घरबसल्या दररोज 2000 रुपये कमवा… टेलिग्राम ग्रुपमध्ये सामील व्हा" (MR) | 10 | Inflected Marathi forms ("ग्रुपमध्ये", "दररोज") are not covered |

**Speed** (`python scripts/bench.py --runs 500`, 2,000-character inputs, laptop, Windows, Python 3.14):

| Layer | p50 | p95 | p99 |
|---|---|---|---|
| Engine (`analyzer._analyse`) | 20.2 ms | **28.9 ms** | 30.7 ms |
| Full API (`POST /api/analyze`, in-process) | 34.3 ms | **47.1 ms** | 54.2 ms |

Inputs rotate between an English SMS scam, a Hindi scam, a multi-turn chat with links and a genuine bank alert, each made unique so the result cache never helps. The target was p95 under 100 ms. Network time is not included, and on the free Render plan the first request after idle also includes a cold start.

## Security, privacy and accessibility choices

**Privacy:**

- Messages are analysed in memory and never written to disk or logs.
- Logs hold only a request id, the method, the path, the status, the timing and the verdict band.
- Errors never echo input.
- Links are analysed by their spelling alone and never fetched.
- Results mask phone numbers, UPI IDs and emails.
- The site uses no accounts, cookies, analytics or third-party scripts. Theme and language preferences stay in `localStorage`.
- The service worker caches only versioned static files (`/css/`, `/js/` and `/assets/` with a `?v=` hash). It never caches API responses, the page itself, or anything typed or shared.

**Untrusted input:**

- User text is treated as data, never instructions.
- The guard flags and masks text aimed at the checker. That text counts as a scam sign and cancels any genuine-looking counter-evidence.
- Input is length-checked before parsing, request bodies are capped, NUL characters are rejected, and context fields are strict enums.

**Web hardening:**

- Content-Security-Policy `default-src 'self'` with no `unsafe-inline` or `unsafe-eval`.
- HSTS, `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, a restrictive `Permissions-Policy`, COOP and CORP.
- No CORS.
- The front end builds the DOM with `textContent` only.
- Per-client token-bucket rate limit, with `429` and `Retry-After`.

**ReDoS:**

- Every data pattern is checked at startup: no unbounded `*`, bounded repeats ≤ 64 and no quantified groups.
- A timing test runs adversarial input.

**Accessibility:**

- Skip link, landmarks and visible focus.
- 44 px touch targets.
- Live regions for results.
- The chart has a full text-table equivalent, and flags are focusable with explanations.
- Respects `prefers-reduced-motion`.
- Colour contrast is tested at WCAG AA in light and dark themes.
- axe-core scans every view in both themes in CI. Keyboard-only use is tested in a real browser.
- Hindi and Marathi set the page `lang` attribute for correct screen-reader voices.

[SECURITY.md](SECURITY.md) explains how to report issues.

## Assumptions and limitations

- **Synthetic data.** Weights were tuned by hand on synthetic examples, not on real complaint data. The evaluation set is small, so treat the numbers as a sanity check, not a benchmark.
- **Rules miss things.** Novel or cleverly worded scams can score low. A low score means "no strong scam signs found", never "safe".
- **No sender verification.** Tripwire can't see who really sent a message, check SPF or DKIM, look up a phone number or listen to calls. Email-header checks only cover headers you paste.
- **Not legal or banking advice.** For decisions, use your bank's official app or helpline and the official portals below.
- **Static URL checks only.** A brand-new phishing domain with no lookalike, keyword or risky TLD features can pass.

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

## Built with AI coding assistants

This project was built in one day with the help of an AI coding assistant, used for scaffolding, data drafting, tests and review. Every design decision, data file and number in this README was checked by running the code. Commits are authored by the project owner.

## Licence

MIT. See [LICENSE](LICENSE).
