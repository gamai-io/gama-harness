"""Extracted from gama_harness (_last_file_for) into gama_core.sessions.last_file_for; live harness context resolved at call time."""


def _last_file_for(harness, sid):
    """STRICT per-sid: with a sid NEVER return a file from another session (global only when there is no sid)."""
    h = harness
    _LAST_FILE = h._LAST_FILE
    try:
        _s = str(sid or "")
        if _s:
            return _LAST_FILE._by_sid.get(_s)
        return _LAST_FILE._g
    except Exception:
        return None

