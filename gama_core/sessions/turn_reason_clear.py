"""Extracted from gama_harness (_turn_reason_clear) into gama_core.sessions.turn_reason_clear; live harness context resolved at call time."""


def _turn_reason_clear(harness, sid):
    h = harness
    _TURN_REASON = h._TURN_REASON
    _TURN_REASON_CHUNKS = h._TURN_REASON_CHUNKS
    _TURN_REASON_LOCK = h._TURN_REASON_LOCK
    try:
        _s = str(sid or "").strip()
        with _TURN_REASON_LOCK:
            _TURN_REASON.pop(_s, None)
            _TURN_REASON_CHUNKS.pop(_s, None)
    except Exception:
        pass

