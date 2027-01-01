"""Extracted from gama_harness (_stream_register) into gama_core.runtime.stream_register; live harness context resolved at call time."""


def _stream_register(harness, q, sid=""):
    h = harness
    _STREAM_LOCK = h._STREAM_LOCK
    _STREAM_SID_MAP = h._STREAM_SID_MAP
    _STREAM_SUBS = h._STREAM_SUBS
    with _STREAM_LOCK:
        _STREAM_SUBS.append(q)
        try:
            _STREAM_SID_MAP[q] = str(sid or "")
        except Exception:
            pass

