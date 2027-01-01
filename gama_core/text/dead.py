"""Extracted from gama_harness (_dead) into gama_core.text.dead; live harness context resolved at call time."""


def _dead(harness, tag, ttl=900):
    h = harness
    _DEAD = h._DEAD
    _DEAD_LOCK = h._DEAD_LOCK
    time = h.time
    try:
        with _DEAD_LOCK:
            ts = _DEAD.get(tag)
        return ts is not None and (time.time() - ts) < ttl
    except Exception:
        return False

