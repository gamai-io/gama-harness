"""Extracted from gama_harness (_session_rename) into gama_core.sessions.session_rename; live harness context resolved at call time."""


def _session_rename(harness, sid, name):
    """SESSION_NAME_V1: persistent session name in _sessions_meta.json (GET /sessions returns name)."""
    h = harness
    SESS_META = h.SESS_META
    _sess_deque = h._sess_deque
    _sess_meta_save = h._sess_meta_save
    log = h.log
    time = h.time
    _sid = str(sid or "").strip()
    _nm = " ".join(str(name or "").split())[:120]
    if not _sid:
        return {"ok": False, "err": "sid is required"}
    if not _nm:
        return {"ok": False, "err": "name je obavezan"}
    if len(_sid) > 200:
        return {"ok": False, "err": "sid predug"}
    _cur = dict(SESS_META.get(_sid) or {})
    _cur["name"] = _nm
    _cur.setdefault("ts", int(time.time()))
    _cur.setdefault("n", len(_sess_deque(_sid)))
    SESS_META[_sid] = _cur
    _sess_meta_save()
    try:
        log("SESSION_NAME_V1 sid=%s name=%s" % (_sid[:50], _nm[:60]))
    except Exception:
        pass
    return {"ok": True, "sid": _sid, "name": _nm}

