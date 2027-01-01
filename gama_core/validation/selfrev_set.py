"""Extracted from gama_harness (_selfrev_set) into gama_core.validation.selfrev_set; live harness context resolved at call time."""


def _selfrev_set(harness, sid, text):
    h = harness
    _SELFREV = h._SELFREV
    _SELFREV_LOCK = h._SELFREV_LOCK
    try:
        with _SELFREV_LOCK:
            _SELFREV[str(sid or "")] = str(text or "")
    except Exception:
        pass

