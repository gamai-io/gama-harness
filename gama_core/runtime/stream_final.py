"""Extracted from gama_harness (stream_final) into gama_core.runtime.stream_final; live harness context resolved at call time."""


def stream_final(harness, say, engine="", fastpath=""):
    """STREAM_FINAL_V1 (20.10.2026): typewriter stream of the final answer in /stream (for tool tasks without token stream)."""
    h = harness
    _STREAMED_FLAG = h._STREAMED_FLAG
    _cur_sid_any = h._cur_sid_any
    _emit_stop_event = h._emit_stop_event
    _stop_flagged = h._stop_flagged
    _streamed_sid_get = h._streamed_sid_get
    _ui_phase = h._ui_phase
    emit_event = h.emit_event
    try:
        _ui_phase("answering")
        _s = str(say or "")
        if not _s or len(_s) < 30:
            return
        _fsid0 = _cur_sid_any()
        if getattr(_STREAMED_FLAG, "on", False) or _streamed_sid_get(_fsid0):
            return  # STREAMED_BY_SID_V1: token-stream from worker thread is also visible in the /chat thread
        _eng = str(engine or "")
        _fp = str(fastpath or "")
        if _eng in ("chat", "fast-chat", "cheap") or _fp in ("cheap",):
            return
        _fsid = _cur_sid_any()
        for _i in range(0, len(_s), 1024):  # STREAM_FINAL_NO_SLEEP_V1: browser rAF paces UI, no server typewriter sleep
            if _stop_flagged(_fsid):
                _emit_stop_event(_fsid)
                break
            emit_event({"type": "gama_text", "text": _s[_i:_i + 1024]})
        try:
            _ui_phase("done")
        except Exception:
            pass
    except Exception:
        pass

