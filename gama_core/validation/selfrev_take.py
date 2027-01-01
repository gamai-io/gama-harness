"""Extracted from gama_harness (_selfrev_take) into gama_core.validation.selfrev_take; live harness context resolved at call time."""


def _selfrev_take(harness, sid):
    h = harness
    _SELFREV = h._SELFREV
    _SELFREV_LOCK = h._SELFREV_LOCK
    try:
        with _SELFREV_LOCK:
            return _SELFREV.pop(str(sid or ""), "")
    except Exception:
        return ""

