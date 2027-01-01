"""Extracted from gama_harness (_chat_deadline_fire) into gama_core.runtime.chat_deadline_fire; live harness context resolved at call time."""


def _chat_deadline_fire(harness, sid, nonce, secs):
    """CHAT_DEADLINE_V1: a request lasting longer than the limit is stopped with a clear message."""
    h = harness
    _CHAT_DL = h._CHAT_DL
    _CHAT_DL_LOCK = h._CHAT_DL_LOCK
    _STOP_FLAGS = h._STOP_FLAGS
    _STOP_FLAGS_LOCK = h._STOP_FLAGS_LOCK
    log = h.log
    time = h.time
    try:
        with _CHAT_DL_LOCK:
            _cur = _CHAT_DL.get(sid)
            if (not _cur) or _cur[0] != nonce:
                return
            _cur[2] = True          # our timer fired -> disarm may clear the stop flag
        with _STOP_FLAGS_LOCK:
            _STOP_FLAGS[sid] = time.time()
        log("CHAT_DEADLINE_V1: sid=%s prekoracio %.0fs -> zaustavljam" % (sid[:24], secs), "warn")
    except Exception:
        return

