"""Extracted from gama_harness (_turn_gen_new) into gama_core.sessions.turn_gen_new; live harness context resolved at call time."""


def _turn_gen_new(harness, sid):
    h = harness
    _TURN_GEN = h._TURN_GEN
    _TURN_GEN_LOCK = h._TURN_GEN_LOCK
    try:
        _s = str(sid or "")
        with _TURN_GEN_LOCK:
            _g = int(_TURN_GEN.get(_s) or 0) + 1
            _TURN_GEN[_s] = _g
            if len(_TURN_GEN) > 4000:
                for _k in list(_TURN_GEN.keys())[:1000]:
                    _TURN_GEN.pop(_k, None)
            return _g
    except Exception:
        return None

