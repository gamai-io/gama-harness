"""Extracted from gama_harness (_deadline_clear) into gama_core.runtime.deadline_clear; live harness context resolved at call time."""


def _deadline_clear(harness, sid):
    h = harness
    _DEADLINE_HIT = h._DEADLINE_HIT
    _DEADLINE_LOCK = h._DEADLINE_LOCK
    try:
        with _DEADLINE_LOCK:
            _DEADLINE_HIT.pop(str(sid or ""), None)
    except Exception:
        pass

