"""Independent test for Signal 2 (stylometry). No network required.

    source .venv/bin/activate && python tests/test_signal_style.py

Prints raw metric values + per-metric AI-likeness + combined p_ai_style so the
normalization constants in config.py can be eyeballed and tuned.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from signals import signal_style
from test_inputs import CASES


def main():
    print(f"{'case':<28}{'p_ai_style':>11}{'cv':>20}{'ttr':>16}{'punct':>16}")
    for name, _expected, text in CASES:
        r = signal_style(text)
        m = r["metrics"]
        cv = m["sentence_length_cv"]
        ttr = m["type_token_ratio"]
        pn = m["punctuation"]
        print(
            f"{name:<28}{r['p_ai']:>11}"
            f"   raw={str(cv['raw']):<7} ai={cv['ai_likeness']:<6}"
            f" raw={str(ttr['raw']):<7} ai={ttr['ai_likeness']:<6}"
            f" raw={str(pn['raw']):<7} ai={pn['ai_likeness']:<6}"
        )


if __name__ == "__main__":
    main()
