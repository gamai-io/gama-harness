"""Extracted from gama_harness (_streamed_sid_get) into gama_core.runtime.streamed_sid_get; live harness context resolved at call time."""


def _streamed_sid_get(harness, sid):
    h = harness
    _STREAMED_LOCK = h._STREAMED_LOCK
    _STREAMED_SIDS = h._STREAMED_SIDS
    try:
        with _STREAMED_LOCK:
            return str(sid or "") in _STREAMED_SIDS
    except Exception:
        return False

