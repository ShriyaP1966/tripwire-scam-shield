# Architecture

Tripwire is one FastAPI service that serves both the JSON API and a static, build-free front end.
All scam knowledge lives in versioned JSON files. Python holds logic only.

```mermaid
flowchart LR
  subgraph Browser["Browser (vanilla ES modules, no build)"]
    UI[web/js/app.js<br/>router, form, i18n] --> R[render.js, views.js<br/>tabs/*.js lazy via import()]
    SW[sw.js<br/>static cache + share target]
  end
  UI -- "POST /api/analyze" --> API
  subgraph Server["FastAPI (app/)"]
    API[api/analyze.py] --> AN[engine/analyzer.py]
    AN --> N[normalise] --> G[guard] --> E[entities]
    E --> S[signals] --> U[urls] --> EH[email_headers]
    EH --> C[counter] --> SC[scoring] --> AD[advice]
  end
  subgraph Data["data/ + i18n/ (validated at start-up)"]
    D[(signals, brands, url_rules,<br/>playbooks, plans, resources,<br/>advice, context, scoring)]
  end
  D -. "knowledge.py / extras.py<br/>load, validate, compile once" .-> AN
```

## Layers and their rules

| Layer | Path | Responsibility | May import |
|---|---|---|---|
| HTTP | `app/api/` | Routes, request and response models, rate limiting, status codes | `core`, `engine`, `schemas` |
| Cross-cutting | `app/core/` | Settings from the environment, security headers and cache policy, body-size cap, token bucket, structured errors, request logging (never message text) | standard library, Starlette |
| Engine | `app/engine/` | Pure functions from text and context to an explained verdict. No I/O except loading data at start-up | `schemas`, other engine modules |
| Knowledge | `data/`, `i18n/` | Every signal, weight, brand, TLD, playbook, plan, helpline, advice rule and UI string | - |
| Front end | `web/` | Rendering only. User text goes through `textContent`, never HTML parsing | same-origin API |

Dependencies point one way: `api → engine → knowledge`. The engine never imports from `api` or `core`.

## The analysis pipeline (`app/engine/analyzer.py`)

1. **Find** (`_find`)
   - `normalise.build_view` makes one folded view of the text: NFKC, confusable letters, Devanagari digits, lower case. It keeps a map back to the original offsets.
   - `guard.detect` flags text aimed at the checker. `guard.mask` blanks it out, so no later stage can be steered by it.
   - `entities.extract` finds phones, UPI ids, emails, amounts and remote-access apps, and masks them.
   - `signals.find_signals` matches multilingual patterns compiled once from `data/signals/`. It skips negated matches ("we will never ask for your OTP").
   - `urls.analyse_url` checks each link statically, and never fetches it:
     - shorteners, punycode and mixed scripts
     - homographs, lookalikes and brand mismatch
     - IP hosts, the userinfo trick, odd ports, plain http and `.apk` links
     - risky TLDs, free hosting and `upi://` links
   - `email_headers.analyse` checks pasted From, Reply-To, Return-Path and Authentication-Results headers.
   - `counter.evaluate` finds reasons the message may be genuine. Strong risk categories rule some of them out.
2. **Ledger** (`_risk_groups`, `_counter_lines`): one line per signal or rule, grouped by category, plus context modifiers.
3. **Score** (`score_lines`)
   - Weighted log-odds from the prior, with decay and a cap per category.
   - Counter-evidence is capped. It cannot override a credential or payment demand, and it is cancelled entirely when the guard fires.
   - The score is `sigmoid(logit)`, clamped to 1-99. The ledger sums exactly to the logit.
4. **Explain**: the band, the uncertainty, a one-sentence reason, and a counterfactual ("without the strongest sign the score would be N").
5. **Guide** (`advice.attach`):
   - playbook match, current stage and next-move forecast
   - the context-aware action plan, and golden-hour damage control whenever the user says something already happened
   - ask-back verifier questions and the family alert text

Results are cached in memory (256 entries, keyed by a SHA-256 of the request), so repeat checks are instant. Nothing is written to disk.

## Start-up validation

`knowledge.load_knowledge` and `extras.load_into` refuse to start the app if anything in the data is wrong:

- a data file fails its pydantic schema (unknown fields are rejected)
- a pattern could backtrack badly: no `*`, `+` only after `\s`, bounded repeats ≤ 64, no quantified groups
- a cross-reference is broken: a playbook naming a missing signal, an advice rule naming a missing band, a plan missing for an "already happened" answer
- an i18n key used by the data is missing

The data version shown in the UI is the manifest version plus a hash of every knowledge file.

## Front end

`web/index.html` loads `js/app.js` as a module. There are no inline scripts or styles, so the CSP can be `script-src 'self'; style-src 'self'`.

| File | Role |
|---|---|
| `app.js` | Hash router, form, language and theme, share-target intake, service-worker registration |
| `render.js` | Verdict, gauge, highlighted message, playbook stepper, plans, verifier, family card |
| `xray.js` | Waterfall chart plus the same ledger as a table |
| `views.js` | Shared loading/error helpers and the helplines panel (loaded at boot) |
| `tabs/*.js`, `xray.js` | One module per tab (Playbooks, Already happened?, Practice, About, X-ray), loaded with `import()` the first time that tab opens, with the same `?v=` version so the service worker caches them |
| `share.js` | Family alert image, drawn on a canvas on the device |
| `dom.js` | `h()` / `s()` element builders: text only, never HTML strings |
| `i18n.js` | String tables and the `lang` attribute |
| `sw.js` | Caches only `?v=`-versioned static files. Turns Android shares into `#/check?share=` |

## Where to change things

| To change | Edit |
|---|---|
| Add a scam phrase or language variant | `data/signals/<category>.json` (patterns per language), then `python scripts/eval.py` |
| Add a brand or official domain | `data/brands.json` |
| Re-weight anything | the JSON file that defines it. `tests/test_no_hardcoding.py` fails if a weight appears in Python |
| Add a scam script | `data/playbooks/<id>.json` and its strings in `i18n/*.json` |
| Add a UI string | all three files in `i18n/`. `scripts/check_i18n.py` checks parity |
