"""Central configuration for Provenance Guard.

All tunable constants live here so the detection pipeline, scoring, and labels
can be retuned without touching application logic (see planning.md §1, §2).
"""

import os

# --- Groq / Signal 1 (LLM classifier) ---
GROQ_MODEL = "llama-3.3-70b-versatile"
GROQ_TEMPERATURE = 0          # deterministic classification
GROQ_TIMEOUT_SECONDS = 20     # fail to the stylometry fallback rather than hang
GROQ_API_KEY_ENV = "GROQ_API_KEY"

# --- Signal blend weights (planning.md §1) ---
# Signal 1 is weighted higher as the stronger signal; stylometry retains enough
# weight to pull the blend toward uncertainty when the two disagree.
WEIGHT_LLM = 0.65
WEIGHT_STYLE = 0.35

# Disagreement-aware uncertainty (planning.md §1 step 3): how hard to pull the
# blended probability toward 0.5 when the two signals disagree. 1.0 = pull fully
# proportional to disagreement; 0.0 = no pull.
DISAGREEMENT_PULL = 0.6

# Cap on confidence when only one signal is available (planning.md §1 step 4):
# a single-signal result can never masquerade as high-confidence.
SINGLE_SIGNAL_CONFIDENCE_CAP = 0.75

# Length gate (planning.md §5): below this word count, stylometry is statistically
# unreliable, so we pull p_ai toward 0.5 and hard-cap confidence.
MIN_WORDS_FOR_STYLE = 25
SHORT_TEXT_CONFIDENCE_CAP = 0.30

# --- Signal 2: stylometry normalization constants (planning.md §1, Signal 2) ---
# Each raw metric is mapped to a [0,1] "AI-likeness" via a clamped linear ramp
# between a human-typical anchor and an AI-typical anchor. Tuned against the
# Milestone-4 test inputs (see test_signal_style.py).

# Sentence-length coefficient of variation (std/mean of words per sentence).
# AI prose is uniform (low CV); human prose is bursty (high CV).
CV_AI_ANCHOR = 0.15      # <= this -> fully AI-like (uniform)
CV_HUMAN_ANCHOR = 0.65   # >= this -> fully human-like (bursty)

# Type-token ratio (vocabulary diversity). AI clusters in a smooth mid-high band;
# very low (repetitive) or very high (idiosyncratic) reads more human. Modeled as
# a tent peaking at TTR_AI_CENTER. Lowest weight: it is the noisiest metric.
TTR_AI_CENTER = 0.72
TTR_TENT_WIDTH = 0.28

# Informal-punctuation rate per 100 words: '!', '?', '...', ALLCAPS words,
# standalone lowercase 'i', contractions. High rate -> human; near zero -> AI.
PUNCT_HUMAN_RATE = 6.0   # informal markers per 100 words for a "fully human" read

# Weights for averaging the three stylometric sub-metrics into p_ai_style.
STYLE_METRIC_WEIGHTS = {
    "sentence_length_cv": 0.45,
    "punctuation": 0.40,
    "type_token_ratio": 0.15,
}

# --- Attribution thresholds on p_ai (planning.md §2) ---
THRESHOLD_HUMAN = 0.35   # p_ai <= 0.35  -> likely_human
THRESHOLD_AI = 0.65      # p_ai >= 0.65  -> likely_ai
                         # in between    -> uncertain

ATTR_AI = "likely_ai"
ATTR_HUMAN = "likely_human"
ATTR_UNCERTAIN = "uncertain"

# --- Rate limiting (planning.md cross-cutting) ---
# 10/min is generous for a human creator submitting pieces one at a time, but
# throttles scripted abuse and bounds Groq API cost (the expensive path). The
# 100/day ceiling stops a slow-drip script from running up cost under the minute
# limit. Reasoning is documented in the README.
SUBMIT_RATE_LIMIT = "10 per minute;100 per day"
RATELIMIT_STORAGE_URI = "memory://"

# --- Storage ---
AUDIT_LOG_PATH = os.path.join(os.path.dirname(__file__), "data", "audit_log.json")
