"""Extracted from gama_harness (_main_blocked_for) into gama_core.runtime.main_blocked_for; live harness context resolved at call time."""


def _main_blocked_for(harness):
    """Seconds the main thread has been in a blocking frame (0 = not blocked)."""
    h = harness
    _MAIN_BLOCK = h._MAIN_BLOCK
    sys = h.sys
    threading = h.threading
    time = h.time
    try:
        _fr = sys._current_frames().get(threading.main_thread().ident)
        _fn = str(getattr(getattr(_fr, "f_code", None), "co_name", "") or "")
        _now = time.time()
        if not _fn:
            return 0.0
        if _fn != _MAIN_BLOCK.get("sig"):
            _MAIN_BLOCK["sig"] = _fn
            _MAIN_BLOCK["since"] = _now
            return 0.0
        _fl = _fn.lower()
        if any(_w in _fl for _w in ("acquire", "lock", "wait", "join")):
            return _now - float(_MAIN_BLOCK.get("since") or _now)
    except Exception:
        pass
    return 0.0

