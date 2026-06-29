# Provenance Guard — planning.md

A content-attribution service that estimates whether a piece of text-based content
(poem, short-story excerpt, blog post) reads as **AI-generated** or **human-written**,
returns a calibrated confidence score, and renders a plain-language transparency label.

**Stack:** Python 3 · Flask · flask-limiter · Groq (LLM signal) · pure-Python stylometry.
Storage is a single JSON-backed append-only audit log on disk (no external DB) so the
project stays self-contained and the log is trivially inspectable via `GET /log`.

---

## 1. Detection signals

The pipeline combines **two genuinely independent signals** (one semantic, one
structural), so that agreement between them is informative and disagreement surfaces as
uncertainty rather than false confidence.

### Signal 1 — LLM classification (Groq)
- **What it measures:** holistic semantic and stylistic coherence. We prompt a Groq-hosted
  model to judge whether the passage reads as human- or AI-generated and to return a
  calibrated probability plus a one-line rationale.
- **Why:** captures properties no cheap heuristic can: topic drift, the "too clean / too
  balanced" register of instruction-tuned models, hedging clichés, and rhetorical structure.
- **Model:** `llama-3.3-70b-versatile` on Groq, `temperature=0` for determinism, response
  forced to JSON (`{"p_ai": float in [0,1], "rationale": str}`).
- **Output shape:** a single float `p_ai_llm ∈ [0,1]` = P(AI-generated). Higher ⇒ more AI-like.
- **Failure mode:** if the API errors, times out, or returns malformed JSON, the signal is
  marked `unavailable`; the pipeline falls back to stylometry alone and records reduced
  confidence + the degradation in the audit log (never a hard 500 for a transient API issue).

### Signal 2 — Stylometric heuristics (pure Python, no network)
Measurable statistical properties that differ between human and AI prose. AI text tends to
be **uniform and evenly distributed**; human writing is **burstier and more variable**.
Each sub-metric is normalized to a `[0,1]` "AI-likeness" contribution, then averaged into
`p_ai_style ∈ [0,1]`.

| Metric | What it captures | Human signature | AI signature |
|---|---|---|---|
| **Sentence-length variance** (std dev of words/sentence) | rhythm / burstiness | high variance | low variance (uniform pacing) |
| **Type-token ratio** (unique words / total, length-corrected via moving-average TTR) | vocabulary diversity | varied, sometimes repetitive in bursts | mid-range, smoothly diverse |
| **Punctuation density & variety** (marks per 100 words; share of `;`, `—`, `()`, `!`, `?`) | stylistic texture | irregular, uses dashes/semicolons/exclamation idiosyncratically | regular comma/period-dominant |
| **Function-word / burstiness ratio** (mean-to-variance of common-word spacing) | structural regularity | irregular | regular |

- **Output shape:** a single float `p_ai_style ∈ [0,1]`, plus the raw per-metric values
  (kept in the audit log for transparency and debugging).
- **Why pure Python:** zero cost, deterministic, no network; this guarantees the system still
  produces an answer when the LLM is unavailable.

### Combining the two signals into one confidence score
1. Both signals produce `p_ai ∈ [0,1]`.
2. **Weighted blend:** `p_ai_raw = w_llm · p_ai_llm + w_style · p_ai_style`,
   default `w_llm = 0.65`, `w_style = 0.35`. The LLM is weighted higher because it is the
   stronger signal in practice, but stylometry retains enough weight to pull the blend toward
   uncertainty when the two disagree. Weights live in a config constant so they are tunable.
3. **Agreement-aware uncertainty:** we compute `disagreement = |p_ai_llm − p_ai_style|`.
   When the two signals disagree strongly, we pull the blended probability **toward 0.5**
   (the maximally-uncertain point) proportional to the disagreement. This is the mechanism
   that makes "the two methods conflict" show up as *low confidence* rather than a confident
   wrong answer.
4. **If the LLM is unavailable:** `p_ai_raw = p_ai_style`, and the final confidence is capped
   (e.g. ≤ 0.75) so a single-signal result can never masquerade as high-confidence.

The final reported **confidence** is the distance of the calibrated probability from the
0.5 coin-flip point, rescaled to `[0,1]` (see §2).

---

## 2. Uncertainty representation

### What `confidence = 0.6` means
`p_ai` is a probability of the *AI* class. We separate two reported numbers:
- **`p_ai`**: calibrated probability the content is AI-generated (the raw position on a 0→1 axis).
- **`confidence`**: how far that probability sits from a coin flip, i.e. how *sure* the
  system is of *either* label: `confidence = 2 · |p_ai − 0.5|`, clamped to `[0,1]`.

So `p_ai = 0.6` → `confidence = 0.2` (barely leaning AI, system is *not* sure; this lands
in the **uncertain** band). `p_ai = 0.95` → `confidence = 0.9` (strongly AI, sure).
`p_ai = 0.05` → `confidence = 0.9` (strongly human, sure). This makes a 0.51 result and a
0.95 result produce meaningfully different labels, as required.

### Mapping raw signal outputs → calibrated score
- Each stylometric sub-metric is mapped through a clamped linear transform calibrated against
  a small labeled reference set of known-human and known-AI samples (stored in the repo as
  `calibration_samples/`), choosing thresholds where the metric best separates the two classes.
- The LLM is prompted to emit a probability directly; we keep `temperature=0` for stability.
- The disagreement-pull (§1 step 3) is the final calibration step: it prevents over-confident
  blends when signals conflict.
- **How we test the scores are meaningful (documented in README):** run the labeled reference
  set through the pipeline and check (a) known-human samples score `p_ai` low / land in the
  human band, (b) known-AI samples score high / land in the AI band, (c) deliberately
  ambiguous samples (lightly-edited AI, or terse human text) land in the uncertain band rather
  than being confidently misclassified. We also confirm monotonicity: increasingly AI-like
  inputs produce monotonically increasing `p_ai`.

### Thresholds (on `p_ai`)
| `p_ai` range | Band | Label variant |
|---|---|---|
| `0.00 – 0.35` | **Likely human** | high-confidence human |
| `0.35 – 0.65` | **Uncertain** | uncertain |
| `0.65 – 1.00` | **Likely AI** | high-confidence AI |

Equivalently in confidence terms: `confidence ≥ 0.30` away from 0.5 leaves the uncertain band.
Thresholds are config constants so they can be retuned after calibration.

---

## 3. Transparency label design

Three variants. Each is returned in the API response as `label.title` + `label.body` and is
written in plain language for a non-technical reader. Exact text:

### Variant 1 — High-confidence AI (`p_ai ≥ 0.65`)
> **🤖 Likely AI-generated**
> Our analysis indicates this content was most likely produced by an AI system.
> **Confidence: High ({confidence_pct}%).** Both our writing-style analysis and our
> language model reviewer agreed. This is an automated estimate, not a certainty. The
> creator can contest it.

### Variant 2 — High-confidence human (`p_ai ≤ 0.35`)
> **✍️ Likely human-written**
> Our analysis indicates this content was most likely written by a person.
> **Confidence: High ({confidence_pct}%).** The writing shows the natural variation we
> associate with human authorship. This is an automated estimate, not a certainty.

### Variant 3 — Uncertain (`0.35 < p_ai < 0.65`)
> **❓ Uncertain attribution**
> We could not confidently determine whether this content is AI-generated or
> human-written. **Confidence: Low ({confidence_pct}%).** Our signals disagreed or the
> text was too short or too stylized to call. Treat the result with caution; no
> attribution claim is being made.

`{confidence_pct}` = `round(confidence · 100)`. The README will carry these three variants
verbatim plus a typed description of each.

---

## 4. Appeals workflow

- **Who can appeal:** the content creator (the submitter). Identified by the
  `content_id` returned at submission time; an appeal references that id. (No auth system in
  scope; appeals are tied to the content id, which acts as the claim ticket.)
- **What they provide:** `content_id` + free-text `reasoning` (their argument for why the
  classification is wrong, e.g. "this is my original poem"). Optional `claimed_label`
  (`human` / `ai`).
- **What the system does on receipt:**
  1. Validates the `content_id` exists.
  2. Sets the content's `status` from `classified` → **`under_review`**.
  3. Appends an `appeal` record to the audit log linked to the original decision, capturing:
     `content_id`, `reasoning`, `claimed_label`, `timestamp`, and a snapshot of the original
     `{p_ai, confidence, label, signals}`.
  4. Returns confirmation with the new status. **No automated re-classification** (out of scope).
- **What a reviewer sees** (`GET /appeals` queue): one row per appeal showing the original
  text excerpt, the original decision (`p_ai`, confidence, label, per-signal breakdown), the
  creator's reasoning, the claimed label, the submission + appeal timestamps, and current
  status. Enough context to make a manual human judgment without leaving the queue.

### Endpoints (planned)
| Method | Path | Purpose |
|---|---|---|
| `POST` | `/submit` | Submit content → run pipeline → return result + label (rate-limited) |
| `POST` | `/appeal` | File an appeal against a `content_id` |
| `GET` | `/appeals` | Reviewer queue of open appeals |
| `GET` | `/log` | Structured audit log (≥3 entries visible) |
| `GET` | `/health` | Liveness + whether the LLM signal is currently reachable |

---

## 5. Anticipated edge cases

Specific scenarios this system will handle poorly, and the mitigation:

1. **Minimalist / repetitive poetry.** A human poem built on deliberate repetition and
   simple vocabulary (e.g. a villanelle, or children's verse) has *low* sentence-length
   variance and *low* type-token ratio, the exact stylometric fingerprint of AI text. The
   style signal will over-predict AI. *Mitigation:* the LLM signal usually recognizes poetic
   intent, and the disagreement-pull (§1.3) routes the conflict to the **uncertain** band
   instead of a confident wrong "AI" call. We also enforce a minimum-length gate (below ~60
   words, stylometry is unreliable and confidence is hard-capped).

2. **Lightly human-edited AI text.** A person takes AI output and rewrites a few sentences,
   adds a dash here, varies one sentence length. This defeats stylometry (now "bursty
   enough") and can fool the LLM. The true answer is genuinely ambiguous. *Mitigation:* we do
   not pretend to resolve it; this is precisely the case the uncertain band exists for, and
   the appeals workflow lets the creator contest a wrong call.

3. **Very short submissions** (a haiku, a two-sentence excerpt). Both signals are
   statistically starved; variance/TTR are noise. *Mitigation:* length gate forces the
   uncertain label and caps confidence; the label explicitly says "the text was too short to
   call."

4. **Non-English or code-heavy text.** Stylometric thresholds are calibrated on English prose
   and assume natural-language tokenization; code blocks or other languages will skew metrics.
   *Mitigation:* documented as out of scope; flagged in the rationale when detected, routed to
   uncertain.

5. **Adversarial paraphrasing / "humanizer" tools.** Tools designed to defeat AI detectors
   specifically inflate burstiness and swap vocabulary. By design these push results toward
   uncertain rather than a false "human", which is the honest outcome, since confident
   detection of laundered AI text isn't something this system claims to do.

---

## Cross-cutting requirements

- **Rate limiting** (flask-limiter): default planned limit **10 requests/minute per IP** on
  `/submit` (LLM calls are the expensive, abusable path), with a looser global default for
  read endpoints. Final values + reasoning documented in README. Rationale: 10/min is
  generous for a human creator submitting pieces one at a time, but throttles scripted abuse
  and bounds Groq API cost.
- **Audit log:** append-only structured records. Every decision logs
  `{id, timestamp, text_excerpt, p_ai, confidence, label_variant, signals:{llm, style:{raw
  metrics}}, weights, status}`; every appeal logs its own record linked by `content_id`.
  Exposed via `GET /log` with ≥3 entries seeded for the demo.

---

## Architecture

### Flow 1 — Submission (`POST /submit`)

```
                          raw text (JSON body)
   ┌──────────┐  ──────────────────────────────►   ┌─────────────────────┐
   │  Client  │                                    │  Flask /submit      │
   │ (creator)│  ◄──────────────────────────────   │  (Flask-Limiter:    │
   └──────────┘   response: {content_id, p_ai,     │   10 req/min/IP)    │
                   confidence, label{title,body},  └─────────┬───────────┘
                   signals, status:"classified"}             │ raw text
                                                             ▼
                            ┌─────────────────────────────────────────────────┐
                            │              Detection Pipeline                 │
                            │                                                 │
                  raw text  │   ┌───────────────────┐     ┌────────────────┐  │ raw text
            ┌───────────────┼──►│ Signal 1: Groq    │     │ Signal 2:      │◄─┼──────────┐
            │               │   │ LLM classifier    │     │ Stylometry     │  │          │
            │               │   │ (llama-3.3-70b)   │     │ (pure Python)  │  │          │
            │               │   └─────────┬─────────┘     └───────┬────────┘  │          │
            │               │ p_ai_llm∈[0,1]│            p_ai_style∈[0,1]     │          │
            │               │ + rationale   │            + raw metrics        │          │
            │               │               ▼                    ▼            │          │
            │               │       ┌─────────────────────────────────┐       │          │
            │               │       │  Confidence Scoring             │       │          │
            │               │       │  blend 0.65/0.35 + disagree-    │       │          │
            │               │       │  pull → p_ai, confidence        │       │          │
            │               │       └───────────────┬─────────────────┘       │          │
            │               │           p_ai, confidence                      │          │
            │               │                       ▼                         │          │
            │               │       ┌─────────────────────────────────┐       │          │
            │               │       │  Transparency Label Selector    │       │          │
            │               │       │  band → 1 of 3 variants         │       │          │
            │               │       └───────────────┬─────────────────┘       │          │
            │               └───────────────────────┼─────────────────────────┘          │
            │ raw text fan-out                       │ label{title,body},                │
            └────────────────────────────────────────│ p_ai, confidence, signals ────────┘
                                                      ▼
                                  decision record    ┌─────────────────────┐
                            (id, ts, excerpt, p_ai,  │  Audit Log          │
                             confidence, label,  ───►│  (append-only JSON) │
                             signals, weights,       └─────────┬───────────┘
                             status:"classified")              │ ack
                                                               ▼
                                            response returned to Client (top)
```

### Flow 2 — Appeal (`POST /appeal`)

```
   ┌──────────┐   {content_id, reasoning, claimed_label?}   ┌─────────────────────┐
   │  Client  │  ─────────────────────────────────────────► │  Flask /appeal      │
   │ (creator)│                                             │  validate content_id│
   │          │  ◄───────────────────────────────────────── │                     │
   └──────────┘   response: {content_id,                    └─────────┬───────────┘
                   status:"under_review", appeal_id}                  │ content_id
                                                                      ▼
                                                  ┌───────────────────────────────┐
                                                  │ Status Update                 │
                                                  │ classified → under_review     │
                                                  └───────────────┬───────────────┘
                                                                  │ appeal record +
                                                                  │ original-decision snapshot
                                                                  ▼
                                                  ┌─────────────────────┐
                                                  │  Audit Log          │
                                                  │  (append-only JSON) │
                                                  └──────────┬──────────┘
                                                             │ ack
                                                             ▼
                                            response returned to Client (top)

   (later) reviewer:  GET /appeals ──► Audit Log ──► open appeals + original-decision context
```

**Narrative.** On **submission**, raw text is POSTed to `/submit`; the pipeline runs the two
independent signals (Groq LLM classification and pure-Python stylometry), blends their
probabilities into a single calibrated `p_ai` + `confidence` (pulling toward 0.5 when the
signals disagree), selects one of three transparency-label variants, writes a full decision
record to the append-only JSON audit log, and returns the result + label to the caller. On
**appeal**, the creator POSTs their `content_id` and reasoning to `/appeal`; the system flips
that content's status to `under_review`, appends a linked appeal record (with a snapshot of
the original decision) to the same JSON audit log, and returns confirmation; no
re-classification is performed.

---

## AI Tool Plan

How each implementation milestone will be handed to an AI coding tool: which sections of this
plan I feed it as the spec, what I ask it to generate, and how I verify the output before
moving on. Each milestone builds on the verified artifact of the previous one.

### Milestone 3 — Submission endpoint + first signal
- **Spec provided:** §1 *Detection signals* (Signal 1 — Groq subsection) + the §Architecture
  *Flow 1* diagram and narrative. Also the stack note (Flask, Groq `llama-3.3-70b-versatile`,
  `temperature=0`, JSON-forced response).
- **Ask it to generate:**
  - A Flask app skeleton with the `/submit` route and a `/health` route, reading the Groq key
    from `.env` via `python-dotenv`.
  - `signal_llm(text) -> {"p_ai": float, "rationale": str}`: the Groq classifier function,
    including prompt, JSON parsing, and the `unavailable` fallback path (timeout / malformed
    response) described in §1.
  - A stubbed response shape so `/submit` returns the Signal-1 result end to end.
- **Verify:** call `signal_llm()` directly (a tiny script, not through the endpoint) on a few
  inputs (an obvious ChatGPT-style paragraph, a clearly personal/human paragraph, and a
  malformed/empty input), then confirm `p_ai` moves in the expected direction and the fallback
  triggers cleanly on a forced API error. Only after that wire it through `/submit` and curl it.

### Milestone 4 — Second signal + confidence scoring
- **Spec provided:** §1 *Detection signals* (Signal 2 — stylometry subsection + the combining
  rules) + §2 *Uncertainty representation* (thresholds, `confidence = 2·|p_ai − 0.5|`,
  disagreement-pull) + the §Architecture *Flow 1* diagram (Confidence Scoring box).
- **Ask it to generate:**
  - `signal_style(text) -> {"p_ai": float, "metrics": {...}}`: pure-Python stylometry over the
    four metrics (sentence-length variance, MATTR, punctuation density/variety, burstiness),
    each normalized to a `[0,1]` AI-likeness contribution and averaged.
  - `score(p_ai_llm, p_ai_style) -> {"p_ai", "confidence", "weights"}`: the 0.65/0.35 blend,
    disagreement-pull toward 0.5, single-signal confidence cap, and the length gate.
- **Verify:** run a set of clearly-AI vs clearly-human samples and confirm `p_ai`/`confidence`
  vary *meaningfully* between them (AI high, human low), that conflicting/short samples land in
  the uncertain band rather than flipping confidently, and that scoring is monotonic as inputs
  get more AI-like. Check the LLM-unavailable path caps confidence as specified.

### Milestone 5 — Production layer (labels, appeals, rate limit, audit log)
- **Spec provided:** §3 *Transparency label design* (the three verbatim variants + bands) +
  §4 *Appeals workflow* (who/what/status change/reviewer queue + endpoint table) +
  §Cross-cutting (rate limit, audit log schema) + the §Architecture *Flow 2* diagram/narrative.
- **Ask it to generate:**
  - `select_label(p_ai, confidence) -> {"title", "body", "variant"}` mapping the §2 bands to the
    three §3 variants with `{confidence_pct}` interpolated.
  - The append-only JSON audit-log writer (decision + appeal records per the §Cross-cutting
    schema) and the `/log`, `/appeal`, `/appeals` endpoints.
  - Flask-Limiter applied to `/submit` at 10 req/min/IP.
- **Verify:** craft inputs that land in each band and confirm all **three label variants are
  reachable**; file an appeal against a real `content_id` and confirm status flips
  `classified → under_review`, an appeal record is appended linked to the original decision, and
  it surfaces in `GET /appeals`. Confirm `GET /log` shows ≥3 structured entries and that
  exceeding 10 req/min returns HTTP 429.
