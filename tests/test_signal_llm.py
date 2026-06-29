"""Independent smoke test for Signal 1 (Groq LLM classifier).

Run BEFORE relying on the /submit endpoint:

    source .venv/bin/activate && python tests/test_signal_llm.py

Calls signal_llm() directly on a few inputs and prints the raw output so the
score direction and the graceful-degradation path can be eyeballed.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

from signals import signal_llm

load_dotenv()

CASES = [
    (
        "obvious AI-style",
        "In today's rapidly evolving digital landscape, leveraging artificial "
        "intelligence has become paramount. By harnessing cutting-edge "
        "technologies, organizations can unlock unprecedented value and drive "
        "transformative outcomes across multiple domains.",
    ),
    (
        "clearly human",
        "honestly i wasn't gonna go but Mara texted me at like 11 and said the "
        "band was actually good for once, so i threw on a hoodie and biked over. "
        "freezing. worth it though — we stayed till they kicked us out.",
    ),
    (
        "empty / malformed input",
        "",
    ),
]


def main():
    for name, text in CASES:
        print(f"\n=== {name} ===")
        result = signal_llm(text)
        print(f"  p_ai      : {result['p_ai']}")
        print(f"  available : {result['available']}")
        print(f"  rationale : {result['rationale']}")


if __name__ == "__main__":
    main()
