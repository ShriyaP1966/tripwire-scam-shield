# Security policy

## Reporting a vulnerability

Please open a private security advisory on this repository: **Security → Report a vulnerability**. You can also open an issue without exploit details and ask for a private channel. I aim to reply within 7 days.

Please do not include real victims' messages or personal data in reports.

## What Tripwire promises

- **No storage of input.** Nothing is written to disk or to any database. To answer repeated checks fast, the process keeps the 256 most recent results in memory. They are keyed by a SHA-256 hash of the request, evicted oldest first and gone on restart. Results contain highlighted text spans, so this cache does hold message fragments in RAM for a short time, and nowhere else.
- **No logging of input.** Request logs contain only a request id, method, path, status, duration and verdict band. Error responses never echo input.
- **No outbound requests.** Links in the input are parsed as text and never fetched, resolved or previewed. The service has no API keys and calls no third-party APIs.
- **Installable app, same rules.** The service worker caches only versioned static files (`/css/`, `/js/`, `/assets/` with a `?v=` hash). It never caches `/api/` responses, the page, or anything typed or shared. Text shared from the Android share sheet arrives by POST (so it is never in a URL or access log) and is moved into the URL fragment, which browsers do not send to servers. The app then clears it from the address bar and history.
- **Input is data, not instructions.** Text that tries to instruct the checker (for example "ignore previous instructions") is detected, masked and counted as a scam sign.

## Threat model

**Assets:** the text people paste, which can include personal details, OTPs and bank information; the integrity of the verdict; and the availability of the service.

| Threat | Mitigation | Evidence |
|---|---|---|
| A pasted message leaks through logs, storage or third parties | Nothing is written to disk. Logs hold metadata only. No analytics, cookies or third-party scripts. Results mask phones, UPI ids and emails | `app/core/logging.py`, `tests/test_api.py`, `tests/test_core.py` |
| A scammer writes the message to talk the checker into "safe" | The guard flags, masks and scores manipulation. Counter-evidence is cancelled when the guard fires | `app/engine/guard.py`, `tests/test_guard.py` |
| A pasted link is used for SSRF, or tips off the scammer | Links are parsed as text and never fetched | `app/engine/urls.py` (no network imports) |
| Script injection through message text (XSS) | The DOM is built with `textContent` only. Strict CSP with no inline script or style. A test bans HTML sinks | `web/js/dom.js`, `tests/test_web.py` |
| ReDoS: a crafted message makes a pattern backtrack | Every pattern is checked at start-up (bounded repeats only) and timed against adversarial input | `app/engine/knowledge.py`, `tests/test_redos.py` |
| Oversized or malformed requests | Body cap before parsing, length limit (413), strict schemas (422), NUL rejection | `app/core/bodylimit.py`, `tests/test_api.py` |
| Request flooding | Per-client token bucket (429 + `Retry-After`) with bounded memory | `app/core/ratelimit.py`, `tests/test_core.py` |
| Vulnerable or tampered dependencies | Few dependencies, pinned. `pip-audit` runs in CI. No front-end packages | `requirements.txt`, `.github/workflows/ci.yml` |
| Leaked secrets | There are none: the app needs no API keys. Preflight blocks `.env`, keys and databases from the repository | `scripts/preflight.py` |
| Shared text exposed in URLs or caches | Shares arrive by POST and move to the URL fragment, which is cleared after reading. The service worker caches versioned static files only | `web/sw.js`, `tests/test_pwa.py` |

## Hardening in place

| Area | Control |
|---|---|
| Browser | CSP `default-src 'self'` with no `unsafe-inline` or `unsafe-eval`, `frame-ancestors 'none'`, HSTS, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, restrictive `Permissions-Policy`, COOP, CORP |
| DOM | User text is rendered with `textContent` only. A test fails the build if `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval` or `new Function` appear in the front end |
| API | Strict pydantic schemas (`extra="forbid"`, enum context fields), body-size cap before parsing, text length limit (413), NUL rejection, per-client token-bucket rate limit (429 + `Retry-After`), `Cache-Control: no-store` on API responses, no CORS |
| Regex | Every data-file pattern is checked at startup: no `*`, bounded repeats ≤ 64, no quantified groups except optional `?`. An adversarial-input timing test runs in CI |
| Data | All data files are schema-validated and cross-referenced at startup. The app refuses to start on an invalid file |
| Supply chain | Few dependencies, all with pinned versions (FastAPI, uvicorn, pydantic). `pip-audit` runs on every CI build. No front-end dependencies or build step |
| Repository | `scripts/preflight.py` blocks secrets, `.env`, databases, build output and dependency folders, and checks repository size |

## Out of scope

- Denial of service against the free hosting tier.
- Findings that need a modified client to send input the UI cannot produce, unless they affect the server.
- Classification mistakes (a scam scored low, or a genuine message scored high). Please report these as normal issues, with synthetic or redacted text.
