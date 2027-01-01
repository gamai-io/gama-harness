"""Extracted from gama_harness (gama_sess_fork); live harness context resolved at call time."""


def sess_fork(harness, sid, new_sid=None, token="", at_index=None):
    """MESSAGE_FORK_V1: copy messages into a new sid; at_index (exclusive) copies only up to that index."""
    h = harness
    CONFIG = h.CONFIG
    HIST_MAX = h.HIST_MAX
    SESSIONS = h.SESSIONS
    SESSIONS_LOCK = h.SESSIONS_LOCK
    SESS_META = h.SESS_META
    _re = h._re
    _redact_secrets = h._redact_secrets
    _sess_deque = h._sess_deque
    _sess_meta_touch = h._sess_meta_touch
    _sess_owner_claim = h._sess_owner_claim
    _sess_persist = h._sess_persist
    os = h.os
    time = h.time
    sid = str(sid or "")
    with SESSIONS_LOCK:
        if not sid or sid not in SESSIONS:
            return {"ok": False, "err": "unknown session", "sid": sid}
        import copy as _copy_f
        _msgs = _copy_f.deepcopy(list(SESSIONS.get(sid) or []))
        _parent_meta = dict(SESS_META.get(sid) or {})
    _at = None
    if at_index is not None and at_index != "":
        if isinstance(at_index, bool):
            return {"ok": False, "err": "at_index must be an integer"}
        try:
            _at = int(at_index)
        except Exception:
            return {"ok": False, "err": "at_index must be an integer"}
        if _at < 0:
            return {"ok": False, "err": "at_index ne smije biti negativan", "at_index": _at}
        _at = min(_at, len(_msgs))
        _msgs = _msgs[:_at]
    nsid = str(new_sid or "").strip() or ("%s-fork-%s" % (sid, os.urandom(3).hex()))
    if len(nsid) > 200 or not _re.match(r"^[A-Za-z0-9_.:@|-]{1,200}$", nsid):
        return {"ok": False, "err": "neispravan new_sid"}
    with SESSIONS_LOCK:
        if nsid in SESSIONS:
            return {"ok": False, "err": "session already exists", "sid": nsid}
    _d = _sess_deque(nsid)
    for _m in _msgs[-HIST_MAX:]:
        _d.append(_m)
    try:
        _sess_owner_claim(nsid, token or str(CONFIG.get("token") or ""))
    except Exception:
        pass
    try:
        with SESSIONS_LOCK:
            _fextra = {"parent_sid": sid, "fork_at": _at}
            if _parent_meta.get("plan"):
                _fextra["plan"] = _parent_meta.get("plan")
            _sess_meta_touch(nsid, ts=int(time.time()), n=len(_msgs), extra=_fextra)
    except Exception:
        pass
    _sess_persist()
    _fr = {"ok": True, "sid": nsid, "from": sid, "messages": len(_msgs), "count": len(_msgs),
           "msgs": [{"role": m.get("role"), "content": _redact_secrets(m.get("content"))} for m in _msgs]}
    if _at is not None:
        _fr["at_index"] = _at
    return _fr


