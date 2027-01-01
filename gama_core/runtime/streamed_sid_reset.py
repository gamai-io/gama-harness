"""Extracted from gama_harness (_streamed_sid_reset) into gama_core.runtime.streamed_sid_reset; live harness context resolved at call time."""


def _streamed_sid_reset(harness, sid):
    h = harness
    _STREAMED_LOCK = h._STREAMED_LOCK
    _STREAMED_SIDS = h._STREAMED_SIDS
    try:
        with _STREAMED_LOCK:
            _STREAMED_SIDS.discard(str(sid or ""))
    except Exception:
        pass

