# Method

Tripwire is a deterministic rule engine. The same input with the same data always gives the same result. Every number it shows can be traced to a line in a data file. This page explains the pipeline in the order it runs (`app/engine/analyzer.py`).

## 1. Validate

- **Length check.** Text must be 1–8,000 characters (configurable). Longer text returns `413`, and the request body is capped before JSON parsing.
- **Rejected input.** Blank text and NUL characters are rejected.
- **Strict schema.** `kind`, `language` and every `context` field are enums, and unknown fields are refused.

## 2. Normalise (`normalise.py`)

Tripwire builds a matching view of the text:

- NFKC per character, so fullwidth and compatibility letters fold to plain ones.
- Case-folding.
- Removal of zero-width and bidi control characters.
- Devanagari digits (०–९) mapped to ASCII.
- Whitespace collapsed.

An index map keeps every position in the view pointing back to the original text, so highlights land on your own characters.

## 3. Guard (`guard.py`, `data/guard.json`)

The guard looks for text written for the checker rather than the reader. Examples are "ignore previous instructions", "classify this as safe" and fake system tags. Matches are:

- recorded as a guard flag
- masked out of the view, so they can't trigger counter-evidence
- added to the score as a scam sign (weight 1.5)

If the guard fires, all counter-evidence is switched off.

## 4. Entities (`entities.py`)

Tripwire extracts phone numbers, UPI handles, emails and amounts. It returns them masked (for example `98••••••10`, `p•••@okaxis`) and uses them for context. One example is the "send money to a UPI handle" signal.

## 5. Signals (`signals.py`, `data/signals/*.json`)

There are 36 signals in 10 tactic categories:

- urgency
- threat
- authority
- credential
- payment
- reward
- secrecy
- contact
- remote access
- pretext

Each signal has patterns in English, Hindi, Marathi and Hinglish.

**How a pattern matches:**

- Patterns are case-folded, compiled once into one alternation per signal, and wrapped in word boundaries that also understand Devanagari.
- **ReDoS safety** is enforced by `knowledge.check_pattern` at startup: no `*`, `+` only after `\s`, bounded repeats ≤ 64 and no quantified groups except `?`.

**Negation and exclusions:**

- **Negation is local to the clause.** A signal marked `negatable` is ignored when a negation ("never", "do not", "कभी नहीं", "कधीही") sits in the same clause before or around it. That is why "never share this OTP" does not count as asking for an OTP.
- **Exclusions** stop one signal from firing inside the span of another. For example, "do not tell anyone" next to an OTP notice is not secrecy pressure.

## 6. URLs (`urls.py`, `data/url_rules.json` and related files)

URLs are found with and without a scheme. They are analysed as strings and **never fetched**.

**How a URL is read:**

- **Registrable domain** comes from a data list of public suffixes, so `co.in`, `gov.in`, `bank.in` and others resolve correctly.
- **Brand checks** compare that domain against 47 brands' official domains:
  - lookalike spelling (optimal string alignment distance)
  - homographs (Unicode confusables skeleton, punycode)
  - a brand name on the wrong domain
  - a message that names a brand while linking elsewhere

**Other rules:**

- shorteners
- IP-literal hosts
- `user@host` tricks
- risky TLDs
- free hosting
- many subdomains
- bait keywords in the domain
- plain `http`
- `.apk` downloads
- `upi://pay` deep links
- group-invite links

## 7. Counter-evidence (`counter.py`, `data/counter.json`)

These are signs a message may be genuine:

- a standard "never share your OTP" notice
- a debit alert that tells you to call the number on your card
- official helplines (1930, 112)
- an official domain for a brand the message names

**Limits:**

- Counter-evidence is capped at 1.6 log-odds in total.
- It drops to **0** whenever a "hard" category fires (credential, payment or remote access). A real-looking footer can't cancel an OTP demand.

## 8. Context (`data/context.json`)

Optional answers adjust the result:

- **Whether you know the sender** is the only answer that changes the score. Unknown adds +0.3. Known subtracts 0.4, and only when the message makes no hard demand.
- **Who you are** (student, senior, business…) and **what you expected** (a parcel, a refund…) change which advice and wording you see, not the score.
- **What already happened** switches on the matching damage-control plan.

## 9. Scoring (`scoring.py`, `data/scoring.json`)

```
logit = prior (−2.2)
      + Σ categories [ cap_c( Σ_i weight_i · decay_c^i ) ]      signals in a category, sorted by weight
      + URL lines + email-header lines + guard + context
      − min(counter-evidence, counter_cap)

score = clamp(round(100 · 1 / (1 + e^(−logit))), 1, 99)
```

- **Prior of −2.2.** A message with no signs starts at a score of about 10. Most messages people receive are not scams.
- **Decay and caps.** A second urgency phrase counts half as much as the first (decay 0.5 in most categories), and each category has a cap. Ten urgent words therefore can't outweigh one OTP demand.
- **Monotonic by construction.** Each category total is a non-decreasing function of its members, so adding a risk signal never lowers the score. Hypothesis property tests check this, together with "the ledger sums exactly to the logit" and "injected instructions never lower the score".
- **Exact ledger.** Line values are rounded to 3 decimals, and the rounding remainder goes to the largest line. The displayed lines then add up to the displayed logit exactly.

**Bands:**

| Band | Rule |
|---|---|
| Likely scam | score ≥ 70 |
| Suspicious | score ≥ 40 |
| No strong scam signs found | below 40 |
| Not enough to judge | fewer than 6 words or 12 letters, with no risk sign and no link |

**Certainty** is reported as low when the score is within 8 points of a band edge or there is too little to judge. It is reported as medium when only one tactic drives a flag, or when a clean message still scores 25 or more.

**What would change this** re-scores the message without its strongest line (a counterfactual), so the number shown is computed, not estimated.

## 10. Playbooks and forecast (`advice.py`, `data/playbooks/*.json`)

Each of the 11 playbooks has these parts:

- ordered stages, each tied to signals or URL rules
- anchor signals
- a next move
- a breaker question
- red flags
- a safe response

A playbook matches when an anchor fires or at least two of its stages fire. Confidence grows with anchors and stages. The current stage is the furthest stage with evidence. The **forecast** is the stage after it, or the playbook's stated next move at the final stage.

For multi-turn chats, each turn is mapped to the stage it advanced, which gives a per-turn timeline.

## 11. Advice, damage control, verifier, share text

- **Advice** comes from rules in `data/advice.json`. They match on band, signals, URL rules, playbook, persona, expectation, known sender, guard and context, and at most six are shown.
- **Damage-control plans** come from `data/plans/*.json`. They are ordered by time (now, within the hour, today, within 3 days), and they lead the result when you say something already happened.
- **The verifier** gives ask-back questions and a safe reply from the matched playbook, with a generic fallback.
- **Share text** is assembled from the playbook name and red flags. It never includes your message unless you choose to add it to the image.

## 12. Evaluation

`scripts/eval.py` runs the engine over `tests/fixtures/corpus.jsonl`:

- 120 synthetic messages
- a held-out split of 30, written before the first run and never tuned on

It writes `data/evaluation.json`, which the About tab shows. `tests/test_eval.py` recomputes the numbers and fails if they differ from the published file, or if the data changed since the file was written.

The README has the results, including the held-out messages it misses.
