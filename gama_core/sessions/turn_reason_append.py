"""Extracted from gama_harness (_turn_reason_append) into gama_core.sessions.turn_reason_append; live harness context resolved at call time."""


def _turn_reason_append(harness, sid, text):
    h = harness
    HIST_REASON_MAX = h.HIST_REASON_MAX
    _TURN_REASON = h._TURN_REASON
    _TURN_REASON_CHUNKS = h._TURN_REASON_CHUNKS
    _TURN_REASON_LOCK = h._TURN_REASON_LOCK
    _turn_gen_ok = h._turn_gen_ok
    try:
        _s = str(sid or "").strip()
        if not _s:
            return
        if not _turn_gen_ok(_s):
            return
        _t = str(text or "")
        if not _t:
            return
        with _TURN_REASON_LOCK:
            _ch = _TURN_REASON_CHUNKS.get(_s)
            if not isinstance(_ch, list):
                _old = str(_TURN_REASON.get(_s) or "")
                _ch = [_old] if _old else []
                _TURN_REASON_CHUNKS[_s] = _ch
            _ch.append(_t)
            _tl = sum(len(x) for x in _ch)
            while len(_ch) > 2 and _tl > HIST_REASON_MAX:  # TURN_REASON_O1_V1
                _tl -= len(_ch.pop(0))
            _TURN_REASON[_s] = ""  # keep legacy key lightweight; actual text is in chunks
    except Exception:
        pass

