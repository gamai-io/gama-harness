"""Extracted from gama_harness (_streamed_sid_mark) into gama_core.runtime.streamed_sid_mark; live harness context resolved at call time."""


def _streamed_sid_mark(harness, sid):
    h = harness
    _STREAMED_LOCK = h._STREAMED_LOCK
    _STREAMED_SIDS = h._STREAMED_SIDS
    try:
        _s = str(sid or "")
        if _s:
            with _STREAMED_LOCK:
                if len(_STREAMED_SIDS) > 2000:
                    _STREAMED_SIDS.clear()
                _STREAMED_SIDS.add(_s)
    except Exception:
        pass

