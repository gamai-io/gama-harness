"""Extracted from gama_harness (_turn_reason_get) into gama_core.sessions.turn_reason_get; live harness context resolved at call time."""


def _turn_reason_get(harness, sid):
    h = harness
    HIST_REASON_MAX = h.HIST_REASON_MAX
    _TURN_REASON = h._TURN_REASON
    _TURN_REASON_CHUNKS = h._TURN_REASON_CHUNKS
    _TURN_REASON_LOCK = h._TURN_REASON_LOCK
    try:
        _s = str(sid or "").strip()
        with _TURN_REASON_LOCK:
            _ch = _TURN_REASON_CHUNKS.get(_s)
            if isinstance(_ch, list) and _ch:
                return "".join(str(x) for x in _ch)[-HIST_REASON_MAX:]
            return str(_TURN_REASON.get(_s) or "")
    except Exception:
        return ""

