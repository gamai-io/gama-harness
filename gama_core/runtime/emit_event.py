"""Extracted from gama_harness (gama_emit_event); live harness context resolved at call time."""


def emit_event(harness, d):
    h = harness
    _CUR_SID = h._CUR_SID
    _CUR_SID_V = h._CUR_SID_V
    _STREAMED_FLAG = h._STREAMED_FLAG
    _STREAM_LOCK = h._STREAM_LOCK
    _STREAM_SID_MAP = h._STREAM_SID_MAP
    _STREAM_SUBS = h._STREAM_SUBS
    _evlog_append = h._evlog_append
    _live_append = h._live_append
    _live_clear = h._live_clear
    _sse_ring_add = h._sse_ring_add
    _sse_seq_assign = h._sse_seq_assign
    _stop_flag_get = h._stop_flag_get
    _stream_event = h._stream_event
    _stream_put = h._stream_put
    _streamed_sid_mark = h._streamed_sid_mark
    _streamed_sid_reset = h._streamed_sid_reset
    _turn_gen_ok = h._turn_gen_ok
    _turn_reason_append = h._turn_reason_append
    if not isinstance(d, dict):
        return
    try:
        if str(d.get("type")) == "gama_text" and str(d.get("text") or ""):
            _STREAMED_FLAG.on = True
    except Exception:
        pass
    try:
        _sidv = getattr(_CUR_SID, "v", None)
        if not _sidv:
            try:  # STR01_CTXVAR_SID_V1: tool thread nasljedjuje ContextVar (thread-local ne)
                _sidv = _CUR_SID_V.get()
            except Exception:
                _sidv = None
        if _sidv and "sid" not in d:
            d = dict(d)
            d["sid"] = _sidv
        if _sidv and str(d.get("type")) == "gama_text" and str(d.get("text") or ""):
            _streamed_sid_mark(_sidv)
    except Exception:
        pass
    try:
        _sd = str(d.get("sid") or "")
        if _sd and not _turn_gen_ok(_sd):
            return  # TURN_GEN_V1: stale worker event dropped
        if _sd and str(d.get("type") or "") not in ("gama_stop", "phase", "done", "error") and _stop_flag_get(_sd):
            return
        if _sd and str(d.get("type") or "") == "gama_reset":
            try:
                _streamed_sid_reset(_sd)
            except Exception:
                pass
    except Exception:
        pass
    try:
        _sdl = str(d.get("sid") or "")
        _tyl = str(d.get("type") or "")
        if _sdl and _tyl == "gama_text":
            _live_append(_sdl, d.get("text") or "")
        elif _sdl and _tyl == "gama_reset":
            _live_clear(_sdl)
        elif _sdl and _tyl in ("gama_reason", "reason", "reasoning", "thinking", "reason_delta") and str(d.get("text") or ""):
            _turn_reason_append(_sdl, str(d.get("text") or ""))
        elif _sdl and _tyl == "gama_text":
            pass
    except Exception:
        pass
    # STR01_SID_FALLBACK_V1 removed (2026-12-01): tagging by "single subscriber" is
    try:
        if "sid" not in d and str(d.get("type") or "") in ("gama_text", "gama", "delta", "prose"):
            return
    except Exception:
        pass
    try:
        _evsid = str(d.get("sid") or "")
        if _evsid:
            _evlog_append(_evsid, d)
    except Exception:
        pass
    # SSE_REPLAY_FILL_V1: assign seq + store in replay ring even when no /stream subscriber is connected
    # (previously the ring was only filled by the subscriber loop, so reconnect replay had a hole).
    try:
        _sse_seq_assign(d)
        _ring_sid = str(d.get("sid") or "")
        if _ring_sid:
            _ring_ev = _stream_event(d, _ring_sid)
            if _ring_ev is not None:
                _sse_ring_add(_ring_sid, _ring_ev)
    except Exception:
        pass
    with _STREAM_LOCK:
        subs = list(_STREAM_SUBS)
        try:
            _smap = {q: str(_STREAM_SID_MAP.get(q) or "") for q in subs}
        except Exception:
            _smap = {}
    _d_ev_sid = str(d.get("sid") or "")
    for _q in subs:
        try:
            _q_sid = _smap.get(_q) or ""
            if _d_ev_sid and _q_sid and _q_sid != _d_ev_sid:
                continue  # STREAM_SID_FILTER_V1: don't flood other sessions' queues
        except Exception:
            pass
        _stream_put(_q, d)


