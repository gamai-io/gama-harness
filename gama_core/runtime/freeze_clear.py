"""Extracted from gama_harness (_freeze_clear) into gama_core.runtime.freeze_clear; live harness context resolved at call time."""


def _freeze_clear(harness, sid):
    h = harness
    _FROZEN = h._FROZEN
    _FROZEN_LOCK = h._FROZEN_LOCK
    try:
        with _FROZEN_LOCK:
            _FROZEN.pop(str(sid or ""), None)
    except Exception:
        pass

