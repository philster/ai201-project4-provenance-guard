"""Combined scoring verification (Milestone 4).

    source .venv/bin/activate && python tests/test_scoring.py

Runs both signals on the labeled test inputs, blends them, and prints each
signal separately plus the combined p_ai / confidence / attribution band so the
result can be checked against intuition and against the planning.md thresholds.
Also asserts band edges line up with config thresholds.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

import config
import pipeline
from signals import signal_llm, signal_style
from test_inputs import CASES

load_dotenv()


def verify_thresholds():
    """The mapping must match the bands written in planning.md §2."""
    assert pipeline.attribution_from_p_ai(0.90) == config.ATTR_AI
    assert pipeline.attribution_from_p_ai(config.THRESHOLD_AI) == config.ATTR_AI
    assert pipeline.attribution_from_p_ai(0.50) == config.ATTR_UNCERTAIN
    assert pipeline.attribution_from_p_ai(config.THRESHOLD_HUMAN) == config.ATTR_HUMAN
    assert pipeline.attribution_from_p_ai(0.10) == config.ATTR_HUMAN
    # confidence monotonic away from 0.5
    assert pipeline._confidence_from_p_ai(0.5) == 0.0
    assert pipeline._confidence_from_p_ai(0.95) > pipeline._confidence_from_p_ai(0.6)
    print("threshold/confidence mapping matches planning.md §2  ✓\n")


def main():
    verify_thresholds()
    header = f"{'case':<26}{'expect':<11}{'llm':>6}{'style':>7}{'p_ai':>7}{'conf':>7}  attribution"
    print(header)
    print("-" * len(header))
    for name, expected, text in CASES:
        llm = signal_llm(text)
        style = signal_style(text)
        s = pipeline.score(llm["p_ai"], style["p_ai"], style["word_count"])
        attribution = pipeline.attribution_from_p_ai(s["p_ai"])
        llm_str = "n/a" if llm["p_ai"] is None else f"{llm['p_ai']:.2f}"
        print(
            f"{name:<26}{expected:<11}{llm_str:>6}{style['p_ai']:>7.2f}"
            f"{s['p_ai']:>7.2f}{s['confidence']:>7.2f}  {attribution}"
        )


if __name__ == "__main__":
    main()
