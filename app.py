"""Provenance Guard — Flask application.

POST /submit runs both detection signals (Signal 1: Groq LLM classifier;
Signal 2: stylometry), blends them into a calibrated confidence score, selects
one of three transparency-label variants, and writes a structured entry to the
audit log. POST /appeal lets a creator contest a decision (flips the content's
status to under_review and logs a linked appeal record). GET /log surfaces the
full audit log; GET /health is a liveness probe. /submit is rate-limited via
Flask-Limiter.
(planning.md Architecture, Flow 1 + Flow 2.)
"""

import datetime
import uuid

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

import audit_log
import config
import pipeline
from signals import signal_llm, signal_style

load_dotenv()  # populate GROQ_API_KEY (and friends) from .env

app = Flask(__name__)

# Rate limiting: only /submit is limited (the expensive, abusable LLM path).
# In-memory storage is fine for a single-process dev server (planning.md
# cross-cutting).
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[],
    storage_uri=config.RATELIMIT_STORAGE_URI,
)


def _utc_now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


@app.errorhandler(429)
def rate_limit_exceeded(err):
    return jsonify({
        "error": "rate limit exceeded",
        "detail": str(err.description),
        "limit": config.SUBMIT_RATE_LIMIT,
    }), 429


@app.get("/health")
def health():
    return jsonify({"status": "ok"})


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
@limiter.limit(config.SUBMIT_RATE_LIMIT)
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
    label = pipeline.select_label(scored["p_ai"], scored["confidence"])  # 1 of 3 variants

    # --- Audit log entry: both signals + combined result (planning.md cross-cutting) ---
    audit_log.append({
        "record_type": "decision",
        "content_id": content_id,
        "creator_id": creator_id,
        "timestamp": timestamp,
        "attribution": attribution,
        "p_ai": scored["p_ai"],
        "confidence": scored["confidence"],
        "label_variant": label["variant"],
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
        "appealed": False,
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


@app.post("/appeal")
def appeal():
    """File an appeal against a prior decision (planning.md §4, Flow 2).

    Accepts {content_id, creator_reasoning}. Flips the content's status to
    under_review, appends a linked appeal record snapshotting the original decision,
    and returns confirmation. No automated re-classification (out of scope).
    """
    body = request.get_json(silent=True) or {}
    content_id = body.get("content_id")
    reasoning = body.get("creator_reasoning")

    if not content_id or not isinstance(content_id, str):
        return jsonify({"error": "field 'content_id' is required"}), 400
    if not reasoning or not isinstance(reasoning, str) or not reasoning.strip():
        return jsonify({"error": "field 'creator_reasoning' is required"}), 400

    decision = audit_log.latest_decision(content_id)
    if decision is None:
        return jsonify({"error": f"no submission found for content_id '{content_id}'"}), 404

    appeal_id = str(uuid.uuid4())
    appeal_record = {
        "record_type": "appeal",
        "appeal_id": appeal_id,
        "content_id": content_id,
        "creator_id": decision.get("creator_id"),
        "timestamp": _utc_now_iso(),
        "status": "under_review",
        "appeal_reasoning": reasoning,
        # Snapshot of the original decision, logged alongside the appeal so the
        # audit record is self-contained (required: appeal + original decision).
        "original_decision": {
            "attribution": decision.get("attribution"),
            "p_ai": decision.get("p_ai"),
            "confidence": decision.get("confidence"),
            "label_variant": decision.get("label_variant"),
            "llm_score": decision.get("llm_score"),
            "style_score": decision.get("style_score"),
            "timestamp": decision.get("timestamp"),
            "text_excerpt": decision.get("text_excerpt"),
        },
    }

    audit_log.record_appeal(content_id, appeal_record)

    return jsonify({
        "content_id": content_id,
        "appeal_id": appeal_id,
        "status": "under_review",
        "message": "Appeal received. The content is now under review for manual reassessment.",
    })


if __name__ == "__main__":
    # Port 5001, not 5000: on macOS the AirPlay Receiver (ControlCenter) binds
    # :5000 by default, which causes an "Address already in use" error on startup.
    # Override with the PORT env var if needed.
    import os

    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5001)), debug=True)
