"""Extracted from gama_harness (_taint_mark) into gama_core.security.taint_mark; live harness context resolved at call time."""


def _taint_mark(harness, sid, tool, text):
    """TAINT_MARK_V1: remember that untrusted content was seen in the turn (web/mail/foreign file)."""
    h = harness
    _TAINT = h._TAINT
    _TAINT_LOCK = h._TAINT_LOCK
    time = h.time
    try:
        _s = str(sid or "")
        if not _s:
            return
        with _TAINT_LOCK:
            _d = _TAINT.setdefault(_s, {"ts": time.time(), "src": []})
            _d["ts"] = time.time()
            if tool not in _d["src"]:
                _d["src"] = (_d["src"] + [str(tool)])[-6:]
            if len(_TAINT) > 500:
                for _k in list(_TAINT)[:200]:
                    _TAINT.pop(_k, None)
    except Exception:
        pass

