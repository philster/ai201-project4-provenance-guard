"""Append-only JSON audit log (planning.md cross-cutting + Architecture).

Every attribution decision and (later) every appeal is captured as a structured
record. The whole log is a single JSON array on disk so it is trivially
inspectable via GET /log.
"""

import json
import os
import threading

import config

# Serialize writes so concurrent requests can't corrupt the JSON file.
_lock = threading.Lock()


def _ensure_store():
    os.makedirs(os.path.dirname(config.AUDIT_LOG_PATH), exist_ok=True)
    if not os.path.exists(config.AUDIT_LOG_PATH):
        with open(config.AUDIT_LOG_PATH, "w", encoding="utf-8") as fh:
            json.dump([], fh)


def append(record):
    """Append one structured record (a dict) to the audit log."""
    with _lock:
        _ensure_store()
        with open(config.AUDIT_LOG_PATH, "r", encoding="utf-8") as fh:
            log = json.load(fh)
        log.append(record)
        with open(config.AUDIT_LOG_PATH, "w", encoding="utf-8") as fh:
            json.dump(log, fh, indent=2, ensure_ascii=False)
    return record


def read_all():
    """Return every record in the log (oldest first)."""
    with _lock:
        _ensure_store()
        with open(config.AUDIT_LOG_PATH, "r", encoding="utf-8") as fh:
            return json.load(fh)


def latest_decision(content_id):
    """Return the most recent decision (submission) record for ``content_id``.

    Decision records are the ones written by /submit; appeal records are skipped.
    Returns the record dict, or None if no submission exists for that id.
    """
    with _lock:
        _ensure_store()
        with open(config.AUDIT_LOG_PATH, "r", encoding="utf-8") as fh:
            log = json.load(fh)
    for rec in reversed(log):
        if rec.get("content_id") == content_id and rec.get("record_type") == "decision":
            return rec
    return None


def record_appeal(content_id, appeal):
    """Atomically file an appeal against ``content_id`` (planning.md §4, Flow 2).

    Under a single lock: flips every matching decision record's status from
    ``classified`` to ``under_review`` and appends ``appeal`` to the log. Returns
    True if a matching decision existed (and was updated), False otherwise.
    """
    with _lock:
        _ensure_store()
        with open(config.AUDIT_LOG_PATH, "r", encoding="utf-8") as fh:
            log = json.load(fh)
        matched = False
        for rec in log:
            if rec.get("content_id") == content_id and rec.get("record_type") == "decision":
                rec["status"] = "under_review"
                rec["appealed"] = True
                matched = True
        if not matched:
            return False
        log.append(appeal)
        with open(config.AUDIT_LOG_PATH, "w", encoding="utf-8") as fh:
            json.dump(log, fh, indent=2, ensure_ascii=False)
        return True
