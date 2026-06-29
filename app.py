"""Provenance Guard — Flask application.

POST /submit runs both detection signals (Signal 1: Groq LLM classifier;
Signal 2: stylometry), blends them into a calibrated confidence score, and writes
a structured entry to the audit log. GET /log surfaces the log; GET /health is a
liveness probe. The transparency label has a placeholder until Milestone 5.
(planning.md Architecture, Flow 1.)
"""

import datetime
import uuid

from dotenv import load_dotenv
from flask import Flask, jsonify, request

import audit_log
import config
import pipeline
from signals import signal_llm, signal_style

load_dotenv()  # populate GROQ_API_KEY (and friends) from .env

app = Flask(__name__)


def _utc_now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


@app.get("/health")
def health():
    return jsonify({"status": "ok", "service": "provenance-guard"})


@app.get("/log")
def get_log():
    """Return the audit log as JSON (most recent first).

    In production this would require auth; here it exists for documentation and
    grading visibility (planning.md cross-cutting). Supports ?limit=N.
    """
    entries = list(reversed(audit_log.read_all()))
    limit = request.args.get("limit", type=int)
    if limit is not None and limit >= 0:
        entries = entries[:limit]
    return jsonify({"count": len(entries), "entries": entries})


@app.post("/submit")
def submit():
    body = request.get_json(silent=True) or {}
    text = body.get("text")
    creator_id = body.get("creator_id")

    if not text or not isinstance(text, str) or not text.strip():
        return jsonify({"error": "field 'text' is required and must be a non-empty string"}), 400
    if not creator_id or not isinstance(creator_id, str):
        return jsonify({"error": "field 'creator_id' is required"}), 400

    content_id = str(uuid.uuid4())
    timestamp = _utc_now_iso()

    # --- Run both signals (planning.md Architecture, Flow 1) ---
    llm = signal_llm(text)            # Signal 1: semantic (Groq)
    style = signal_style(text)        # Signal 2: structural (stylometry)

    # --- Confidence scoring: blend + disagreement-pull + caps (planning.md §1, §2) ---
    scored = pipeline.score(llm["p_ai"], style["p_ai"], style["word_count"])
    attribution = pipeline.attribution_from_p_ai(scored["p_ai"])
    label = pipeline.placeholder_label(attribution)  # real variants land in Milestone 5

    # --- Audit log entry: both signals + combined result (planning.md cross-cutting) ---
    audit_log.append({
        "content_id": content_id,
        "creator_id": creator_id,
        "timestamp": timestamp,
        "attribution": attribution,
        "p_ai": scored["p_ai"],
        "confidence": scored["confidence"],
        "llm_score": llm["p_ai"],
        "style_score": style["p_ai"],
        "blend": scored["blend"],
        "disagreement": scored["disagreement"],
        "weights": scored["weights"],
        "scoring_notes": scored["notes"],
        "llm_available": llm["available"],
        "llm_rationale": llm["rationale"],
        "style_metrics": style["metrics"],
        "word_count": style["word_count"],
        "status": "classified",
        "text_excerpt": text[:200],
    })

    return jsonify({
        "content_id": content_id,
        "attribution": attribution,
        "p_ai": scored["p_ai"],
        "confidence": scored["confidence"],
        "label": label,
        "signals": {
            "llm": {
                "p_ai": llm["p_ai"],
                "available": llm["available"],
                "rationale": llm["rationale"],
            },
            "style": {
                "p_ai": style["p_ai"],
                "metrics": style["metrics"],
                "word_count": style["word_count"],
            },
        },
        "scoring": {
            "blend": scored["blend"],
            "disagreement": scored["disagreement"],
            "weights": scored["weights"],
            "notes": scored["notes"],
        },
        "status": "classified",
    })


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
