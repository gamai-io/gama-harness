"""Extracted from gama_harness (_fastpath_stream) into gama_core.fastpath.fastpath_stream; live harness context resolved at call time."""


def _fastpath_stream(harness, say):
    """Za deterministicki engine (math/fastpath) emituj 2-4 gama_text chunka (20-40ms) za SSE."""
    h = harness
    _STREAMED_FLAG = h._STREAMED_FLAG
    _cur_sid_any = h._cur_sid_any
    _stop_flagged = h._stop_flagged
    emit_event = h.emit_event
    time = h.time
    try:
        _s = str(say or "")
        if not _s or len(_s) < 2:
            return 0
        if getattr(_STREAMED_FLAG, "on", False):
            return 0
        _n = 2 if len(_s) < 120 else (3 if len(_s) < 600 else 4)
        _size = max(1, (len(_s) + _n - 1) // _n)
        _sid = _cur_sid_any()
        _sent = 0
        for _i in range(0, len(_s), _size):
            if _sid and _stop_flagged(_sid):
                break
            emit_event({"type": "gama_text", "text": _s[_i:_i + _size]})
            _sent += 1
            try:
                time.sleep(0.03)
            except Exception:
                pass
        return _sent
    except Exception:
        return 0

