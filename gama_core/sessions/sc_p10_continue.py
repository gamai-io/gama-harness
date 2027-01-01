"""Extracted from gama_harness (_sc_p10_continue) into gama_core.sessions.sc_p10_continue; live harness context resolved at call time."""


def _sc_p10_continue(harness, t, raw=None):
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _SC_LAST_SID = h._SC_LAST_SID
    _SC_LOCK = h._SC_LOCK
    _SC_P10_RE = h._SC_P10_RE
    _SC_P10_SAFE = h._SC_P10_SAFE
    _SC_REPLAY = h._SC_REPLAY
    _cur_sid_now = h._cur_sid_now
    _re = h._re
    _sc_candidate = h._sc_candidate
    time = h.time
    if not _SC_P10_RE.match(t):
        return None
    _sc_candidate("continue_retry", t)
    if _re.search(r"\b(?:posalji|posali|salji|posaljes|send)\b", t):
        return None
    try:
        # SC_P10_SID_V1 (2026-12-15, test isolation): explicit _CUR_SID_V is more authoritative
        _sid = str(_CUR_SID_V.get() or _cur_sid_now() or "")
    except Exception:
        _sid = ""
    if not _sid:
        return None
    try:
        with _SC_LOCK:
            _last = dict(_SC_LAST_SID.get(_sid) or {})
    except Exception:
        _last = {}
    if not _last or (time.time() - float(_last.get("ts") or 0)) > 1800:
        return None
    _p = str(_last.get("pattern") or "")
    if _p not in _SC_P10_SAFE:
        return None
    _lt = str(_last.get("text") or "")
    _fn = _SC_REPLAY.get(_p)
    if not _lt or not _fn:
        return None
    try:
        _extra = _fn(_lt, _lt)
    except Exception:
        _extra = None
    if not isinstance(_extra, dict):
        return None
    _out = dict(_extra)
    _out["say"] = "Nastavljam (%s): %s" % (_p, _out.get("say") or "")
    _out["resumed"] = _p
    return _out

