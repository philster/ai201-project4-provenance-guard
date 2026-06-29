"""Detection pipeline orchestration (planning.md Architecture, Flow 1).

Combines Signal 1 (LLM) and Signal 2 (stylometry) into a single calibrated
confidence score, then maps it to an attribution band. The transparency label
(three variants) is implemented in Milestone 5.
"""

import config


def attribution_from_p_ai(p_ai):
    """Map a p_ai probability to a coarse attribution band (planning.md §2)."""
    if p_ai >= config.THRESHOLD_AI:
        return config.ATTR_AI
    if p_ai <= config.THRESHOLD_HUMAN:
        return config.ATTR_HUMAN
    return config.ATTR_UNCERTAIN


def placeholder_label(attribution):
    """Stand-in label until Milestone 5 implements the three real variants."""
    return {
        "variant": "placeholder",
        "title": f"[placeholder] {attribution}",
        "body": "Transparency label text is implemented in Milestone 5.",
    }


def _confidence_from_p_ai(p_ai):
    """confidence = 2 * |p_ai - 0.5|, clamped to [0,1] (planning.md §2)."""
    return max(0.0, min(1.0, 2 * abs(p_ai - 0.5)))


def score(p_ai_llm, p_ai_style, word_count):
    """Combine both signals into a calibrated {p_ai, confidence} (planning.md §1, §2).

    Steps, in order:
      1. Weighted blend of the two signals (0.65 LLM / 0.35 style).
      2. Agreement-aware pull toward 0.5 proportional to how much they disagree.
      3. Single-signal confidence cap if the LLM was unavailable.
      4. Length gate: very short text is pulled toward 0.5 and confidence-capped.

    ``p_ai_llm`` may be None (LLM unavailable); ``p_ai_style`` is always present.
    Returns a dict with p_ai, confidence, the per-step internals, and the weights.
    """
    notes = []

    if p_ai_llm is not None:
        # Step 1: weighted blend.
        blend = config.WEIGHT_LLM * p_ai_llm + config.WEIGHT_STYLE * p_ai_style
        # Step 2: disagreement-aware pull toward 0.5.
        disagreement = abs(p_ai_llm - p_ai_style)
        p_ai = blend + (0.5 - blend) * disagreement * config.DISAGREEMENT_PULL
        confidence_cap = 1.0
        weights = {"llm": config.WEIGHT_LLM, "style": config.WEIGHT_STYLE}
    else:
        # Step 3: only stylometry available -> cap confidence so a single signal
        # can never read as high-confidence.
        blend = p_ai_style
        disagreement = None
        p_ai = p_ai_style
        confidence_cap = config.SINGLE_SIGNAL_CONFIDENCE_CAP
        weights = {"llm": 0.0, "style": 1.0}
        notes.append("llm_unavailable_single_signal")

    # Step 4: length gate.
    if word_count < config.MIN_WORDS_FOR_STYLE:
        # Pull strongly toward 0.5 and hard-cap confidence: too short to call.
        p_ai = 0.5 + (p_ai - 0.5) * 0.4
        confidence_cap = min(confidence_cap, config.SHORT_TEXT_CONFIDENCE_CAP)
        notes.append("short_text_gated")

    p_ai = max(0.0, min(1.0, p_ai))
    confidence = min(_confidence_from_p_ai(p_ai), confidence_cap)

    return {
        "p_ai": round(p_ai, 4),
        "confidence": round(confidence, 4),
        "blend": round(blend, 4),
        "disagreement": round(disagreement, 4) if disagreement is not None else None,
        "weights": weights,
        "notes": notes,
    }
