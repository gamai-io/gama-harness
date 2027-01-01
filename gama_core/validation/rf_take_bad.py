"""Extracted from gama_harness (_rf_take_bad) into gama_core.validation.rf_take_bad; live harness context resolved at call time."""


def _rf_take_bad(harness, sid):
    h = harness
    _RF_FINAL_BAD = h._RF_FINAL_BAD
    _RF_FINAL_LOCK = h._RF_FINAL_LOCK
    try:
        with _RF_FINAL_LOCK:
            return _RF_FINAL_BAD.pop(str(sid or ""), "")
    except Exception:
        return ""

