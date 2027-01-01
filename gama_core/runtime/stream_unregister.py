"""Extracted from gama_harness (_stream_unregister) into gama_core.runtime.stream_unregister; live harness context resolved at call time."""


def _stream_unregister(harness, q):
    h = harness
    _STREAM_LOCK = h._STREAM_LOCK
    _STREAM_SID_MAP = h._STREAM_SID_MAP
    _STREAM_SUBS = h._STREAM_SUBS
    with _STREAM_LOCK:
        try:
            _STREAM_SUBS.remove(q)
        except ValueError:
            pass
        try:
            _STREAM_SID_MAP.pop(q, None)
        except Exception:
            pass

