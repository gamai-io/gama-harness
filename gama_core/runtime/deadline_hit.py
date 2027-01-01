"""Extracted from gama_harness (_deadline_hit) into gama_core.runtime.deadline_hit; live harness context resolved at call time."""


def _deadline_hit(harness, sid=None):
    h = harness
    _DEADLINE_HIT = h._DEADLINE_HIT
    _DEADLINE_LOCK = h._DEADLINE_LOCK
    _DEADLINE_TTL = h._DEADLINE_TTL
    time = h.time
    if not sid:
        return False
    try:
        with _DEADLINE_LOCK:
            _v = _DEADLINE_HIT.get(str(sid))
            if _v is None:
                return False
            if (time.time() - _v) > _DEADLINE_TTL:
                _DEADLINE_HIT.pop(str(sid), None)
                return False
            return True
    except Exception:
        return False

