"""Provenance Guard — Flask application.

Milestone 3: POST /submit runs Signal 1 (Groq LLM classifier), returns a
content_id + attribution + placeholder confidence/label, and writes a structured
entry to the audit log. (planning.md Architecture, Flow 1.)
"""

import datetime
import uuid

from dotenv import load_dotenv
from flask import Flask, jsonify, request

import audit_log
import config
import pipeline
from signals import signal_llm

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

    # --- Signal 1: Groq LLM classifier ---
    llm = signal_llm(text)
    llm_score = llm["p_ai"]

    if llm["available"]:
        attribution = pipeline.attribution_from_p_ai(llm_score)
        confidence = pipeline.placeholder_confidence(llm_score)
    else:
        # Signal 1 unavailable. Real fallback to stylometry arrives in Milestone 4;
        # for now we record the degradation honestly rather than guessing.
        attribution = config.ATTR_UNCERTAIN
        confidence = None

    label = pipeline.placeholder_label(attribution)

    # --- Audit log entry (planning.md cross-cutting) ---
    audit_log.append({
        "content_id": content_id,
        "creator_id": creator_id,
        "timestamp": timestamp,
        "attribution": attribution,
        "confidence": confidence,
        "llm_score": llm_score,
        "llm_available": llm["available"],
        "llm_rationale": llm["rationale"],
        "status": "classified",
        "text_excerpt": text[:200],
    })

    return jsonify({
        "content_id": content_id,
        "attribution": attribution,
        "confidence": confidence,
        "label": label,
        "signals": {
            "llm": {
                "p_ai": llm_score,
                "available": llm["available"],
                "rationale": llm["rationale"],
            },
        },
        "status": "classified",
    })


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
