"""Extracted from gama_harness (_agent_mode_set) into gama_core.sessions.agent_mode_set; live harness context resolved at call time."""


def _agent_mode_set(harness, sid, mode):
    h = harness
    _AGENT_MODES = h._AGENT_MODES
    _AGENT_MODES_LOCK = h._AGENT_MODES_LOCK
    time = h.time
    try:
        _m = str(mode or "").strip().lower()
        if _m not in ("manual", "acceptedits", "accept_edits", "plan", "bypass", "auto"):
            return
        if _m == "accept_edits":
            _m = "acceptedits"
        with _AGENT_MODES_LOCK:
            _AGENT_MODES[str(sid or "")] = (_m, time.time())
    except Exception:
        pass

