"""Extracted from gama_harness (_sess_deque) into gama_core.sessions.sess_deque; live harness context resolved at call time."""


def _sess_deque(harness, sid):
    h = harness
    HIST_MAX = h.HIST_MAX
    SESSIONS = h.SESSIONS
    SESSIONS_LOCK = h.SESSIONS_LOCK
    deque = h.deque
    sid = sid or "default"
    with SESSIONS_LOCK:
        d = SESSIONS.get(sid)
        if d is None:
            d = deque(maxlen=HIST_MAX)
            SESSIONS[sid] = d
            try:  # SESSION_TOMBSTONES_V1: recreated session clears stale deletion marker
                _td = getattr(h, "_SESS_DELETED", None)
                if _td is not None:
                    _td.discard(str(sid))
            except Exception:
                pass
        return d

