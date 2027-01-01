"""Extracted from gama_harness (_emit_text) into gama_core.runtime.emit_text; live harness context resolved at call time."""


def _emit_text(harness, s, chunk=48):
    """STREAM_ENGINE_V1: ispisi tekst odgovora uzivo (chunk po chunk) u /stream — za engine grane."""
    h = harness
    _cur_sid_any = h._cur_sid_any
    _emit_stop_event = h._emit_stop_event
    _stop_flagged = h._stop_flagged
    emit_event = h.emit_event
    time = h.time
    try:
        _s = str(s or "")
        _n = max(1, (len(_s) + chunk - 1) // chunk)
        _d = min(0.015, 1.2 / _n) if _n else 0.0
        _esid = _cur_sid_any()
        for i in range(0, len(_s), chunk):
            if _stop_flagged(_esid):  # CRITICAL_STOP_CHUNK_V1
                _emit_stop_event(_esid)
                break
            emit_event({"type": "gama_text", "text": _s[i:i + chunk]})
            if _d:
                time.sleep(_d)
    except Exception:
        pass

