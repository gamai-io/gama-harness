"""Extracted from gama_harness (_prior_task_exists) into gama_core.sessions.prior_task_exists; live harness context resolved at call time."""


def _prior_task_exists(harness, sid):
    """Whether the session contains a previous REAL task (not greeting/clarify/resume)."""
    h = harness
    _HAJDE_RE = h._HAJDE_RE
    _RESUME_RE = h._RESUME_RE
    _chat_only = h._chat_only
    _diag_phrase = h._diag_phrase
    _sess_deque = h._sess_deque
    try:
        for _m in list(_sess_deque(sid)):
            if not isinstance(_m, dict) or _m.get("role") != "user":
                continue
            _t = str(_m.get("content") or "").strip()
            if not _t or _RESUME_RE.match(_t) or _HAJDE_RE.match(_t) or _diag_phrase(_t):
                continue
            try:
                if not _chat_only(_t):
                    return True
            except Exception:
                return True
    except Exception:
        pass
    return False

