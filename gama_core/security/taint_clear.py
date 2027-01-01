"""Extracted from gama_harness (_taint_clear) into gama_core.security.taint_clear; live harness context resolved at call time."""


def _taint_clear(harness, sid=None):
    h = harness
    _TAINT = h._TAINT
    _TAINT_LOCK = h._TAINT_LOCK
    try:
        with _TAINT_LOCK:
            if sid is None:
                _TAINT.clear()
            else:
                _TAINT.pop(str(sid or ""), None)
    except Exception:
        pass

