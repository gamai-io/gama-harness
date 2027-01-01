"""Extracted from gama_harness (_deadline_mark) into gama_core.runtime.deadline_mark; live harness context resolved at call time."""


def _deadline_mark(harness, sid):
    h = harness
    _DEADLINE_HIT = h._DEADLINE_HIT
    _DEADLINE_LOCK = h._DEADLINE_LOCK
    _DEADLINE_TTL = h._DEADLINE_TTL
    time = h.time
    if not sid:
        return
    try:
        _now = time.time()
        with _DEADLINE_LOCK:
            _DEADLINE_HIT[str(sid)] = _now
            if len(_DEADLINE_HIT) > 2000:
                for _k, _v in list(_DEADLINE_HIT.items()):
                    if (_now - _v) > _DEADLINE_TTL:
                        _DEADLINE_HIT.pop(_k, None)
                while len(_DEADLINE_HIT) > 2000:
                    _DEADLINE_HIT.pop(next(iter(_DEADLINE_HIT)))
    except Exception:
        pass

