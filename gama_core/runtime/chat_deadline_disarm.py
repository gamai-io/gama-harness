"""Extracted from gama_harness (_chat_deadline_disarm) into gama_core.runtime.chat_deadline_disarm; live harness context resolved at call time."""


def _chat_deadline_disarm(harness, sid, nonce):
    h = harness
    _CHAT_DL = h._CHAT_DL
    _CHAT_DL_LOCK = h._CHAT_DL_LOCK
    _STOP_FLAGS = h._STOP_FLAGS
    _STOP_FLAGS_LOCK = h._STOP_FLAGS_LOCK
    try:
        if not nonce:
            return
        _s = str(sid or "")
        _fired = False
        with _CHAT_DL_LOCK:
            _cur = _CHAT_DL.get(_s)
            if _cur and _cur[0] == nonce:
                _CHAT_DL.pop(_s, None)
                _fired = bool(_cur[2])
                try:
                    _cur[1].cancel()
                except Exception:
                    pass
        if _fired:
            with _STOP_FLAGS_LOCK:
                _STOP_FLAGS.pop(_s, None)
    except Exception:
        return

