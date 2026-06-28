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
# Used from Milestone 4 onward. Signal 1 is weighted higher as the stronger signal.
WEIGHT_LLM = 0.65
WEIGHT_STYLE = 0.35

# --- Attribution thresholds on p_ai (planning.md §2) ---
THRESHOLD_HUMAN = 0.35   # p_ai <= 0.35  -> likely_human
THRESHOLD_AI = 0.65      # p_ai >= 0.65  -> likely_ai
                         # in between    -> uncertain

ATTR_AI = "likely_ai"
ATTR_HUMAN = "likely_human"
ATTR_UNCERTAIN = "uncertain"

# --- Rate limiting (planning.md cross-cutting) ---
SUBMIT_RATE_LIMIT = "10 per minute"

# --- Storage ---
AUDIT_LOG_PATH = os.path.join(os.path.dirname(__file__), "data", "audit_log.json")
