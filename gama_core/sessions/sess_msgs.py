"""Extracted from gama_harness (_sess_msgs) into gama_core.sessions.sess_msgs; live harness context resolved at call time."""


def _sess_msgs(harness, sid):
    h = harness
    SESSIONS = h.SESSIONS
    SESSIONS_LOCK = h.SESSIONS_LOCK
    try:
        with SESSIONS_LOCK:
            return [dict(m) for m in list(SESSIONS.get(str(sid) or "") or []) if isinstance(m, dict)]
    except Exception:
        return []

