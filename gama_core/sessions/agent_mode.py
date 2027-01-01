"""Extracted from gama_harness (_agent_mode) into gama_core.sessions.agent_mode; live harness context resolved at call time."""


def _agent_mode(harness, sid):
    h = harness
    _AGENT_MODES = h._AGENT_MODES
    _AGENT_MODES_LOCK = h._AGENT_MODES_LOCK
    time = h.time
    try:
        with _AGENT_MODES_LOCK:
            _v = _AGENT_MODES.get(str(sid or ""))
        if _v and (time.time() - _v[1]) < 86400:
            return _v[0]
    except Exception:
        pass
    return ""

