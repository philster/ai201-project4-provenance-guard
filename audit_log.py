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
