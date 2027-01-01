"""Extracted from gama_harness (_chat_deadline_arm) into gama_core.runtime.chat_deadline_arm; live harness context resolved at call time."""


def _chat_deadline_arm(harness, sid, secs=None):
    h = harness
    _CHAT_DL = h._CHAT_DL
    _CHAT_DL_LOCK = h._CHAT_DL_LOCK
    _chat_deadline_fire = h._chat_deadline_fire
    _threading = h._threading
    os = h.os
    try:
        _s = str(sid or "")
        if not _s:
            return None
        _sec = float(secs if secs is not None else os.environ.get("GAMA_CHAT_MAX_S", "3600"))
        if _sec <= 0:
            return None
        _nonce = os.urandom(4).hex()
        _t = _threading.Timer(_sec, _chat_deadline_fire, args=(_s, _nonce, _sec))
        _t.daemon = True
        with _CHAT_DL_LOCK:
            _old = _CHAT_DL.get(_s)
            _CHAT_DL[_s] = [_nonce, _t, False]
        if _old:
            try:
                _old[1].cancel()
            except Exception:
                pass
        _t.start()
        return _nonce
    except Exception:
        return None

