"""Extracted from gama_harness (_stop_flag_clear) into gama_core.runtime.stop_flag_clear; live harness context resolved at call time."""


def _stop_flag_clear(harness, sid):
    h = harness
    _STOP_FLAGS = h._STOP_FLAGS
    _STOP_FLAGS_LOCK = h._STOP_FLAGS_LOCK
    _s = str(sid or "").strip()
    if not _s:
        return
    with _STOP_FLAGS_LOCK:
        _STOP_FLAGS.pop(_s, None)

