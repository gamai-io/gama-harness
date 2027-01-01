"""Extracted from gama_harness (_evlog_path) into gama_core.runtime.evlog_path; live harness context resolved at call time."""


def _evlog_path(harness, sid):
    h = harness
    _EV_LOG_DIR = h._EV_LOG_DIR
    os = h.os
    try:
        import hashlib as _hl
        _safe = _hl.sha256(("ev|" + str(sid or "")).encode("utf-8", "replace")).hexdigest()[:32]
        return os.path.join(_EV_LOG_DIR, _safe + ".jsonl")
    except Exception:
        return os.path.join(_EV_LOG_DIR, "default.jsonl")

