"""Extracted from gama_harness (_turn_gen_ok) into gama_core.sessions.turn_gen_ok; live harness context resolved at call time."""


def _turn_gen_ok(harness, sid):
    h = harness
    _TURN_GEN = h._TURN_GEN
    _TURN_GEN_LOCK = h._TURN_GEN_LOCK
    _TURN_GEN_V = h._TURN_GEN_V
    try:
        _g = _TURN_GEN_V.get()
        if _g is None:
            return True
        _s = str(sid or "")
        if not _s:
            return True
        with _TURN_GEN_LOCK:
            return int(_TURN_GEN.get(_s) or 0) == int(_g)
    except Exception:
        return True

