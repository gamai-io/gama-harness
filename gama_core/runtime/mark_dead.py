"""Extracted from gama_harness (_mark_dead) into gama_core.runtime.mark_dead; live harness context resolved at call time."""


def _mark_dead(harness, tag, ttl=900):
    h = harness
    _DEAD = h._DEAD
    _DEAD_LOCK = h._DEAD_LOCK
    time = h.time
    try:
        with _DEAD_LOCK:
            _DEAD[tag] = time.time() + ttl
    except Exception:
        pass

