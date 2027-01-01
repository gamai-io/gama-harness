"""Extracted from gama_harness (_jr_path) into gama_core.storage.jr_path; live harness context resolved at call time."""


def _jr_path(harness, sid):
    h = harness
    _JR_DIR = h._JR_DIR
    _re = h._re
    _safe_sid = h._safe_sid
    os = h.os
    try:
        _s = _safe_sid(str(sid or ""))
    except Exception:
        _s = _re.sub(r"[^A-Za-z0-9_.-]", "_", str(sid or ""))
    return os.path.join(_JR_DIR, (_s or "anon") + ".jsonl")

