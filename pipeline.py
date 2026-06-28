"""Detection pipeline orchestration (planning.md Architecture, Flow 1).

Milestone 3: Signal 1 only. attribution is derived from the LLM score; the
confidence score and transparency label are placeholders until Milestone 4
(confidence scoring) and Milestone 5 (label variants) respectively.
"""

import config


def attribution_from_p_ai(p_ai):
    """Map a p_ai probability to a coarse attribution band (planning.md §2)."""
    if p_ai >= config.THRESHOLD_AI:
        return config.ATTR_AI
    if p_ai <= config.THRESHOLD_HUMAN:
        return config.ATTR_HUMAN
    return config.ATTR_UNCERTAIN


# --- Placeholders, replaced in later milestones ---

def placeholder_confidence(p_ai):
    """Stand-in confidence until Milestone 4 wires in real blended scoring.

    Uses the §2 formula on the single available signal so the value is sane,
    but it is NOT yet the calibrated, disagreement-aware score.
    """
    if p_ai is None:
        return None
    return round(2 * abs(p_ai - 0.5), 2)


def placeholder_label(attribution):
    """Stand-in label until Milestone 5 implements the three real variants."""
    return {
        "variant": "placeholder",
        "title": f"[placeholder] {attribution}",
        "body": "Transparency label text is implemented in Milestone 5.",
    }
