"""Extracted from gama_harness (_taint_active) into gama_core.security.taint_active; live harness context resolved at call time."""


def _taint_active(harness, sid, ttl=1800):
    h = harness
    _TAINT = h._TAINT
    _TAINT_LOCK = h._TAINT_LOCK
    time = h.time
    try:
        with _TAINT_LOCK:
            _d = _TAINT.get(str(sid or ""))
        if not _d:
            return []
        if (time.time() - float(_d.get("ts") or 0)) > ttl:
            return []
        return list(_d.get("src") or [])
    except Exception:
        return []

