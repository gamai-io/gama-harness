"""Extracted from gama_harness (gama_sess_export); live harness context resolved at call time."""


def sess_export(harness, sid, raw=False):
    h = harness
    SESSIONS = h.SESSIONS
    SESSIONS_LOCK = h.SESSIONS_LOCK
    SESS_META = h.SESS_META
    _redact_secrets = h._redact_secrets
    time = h.time
    sid = str(sid or "")
    with SESSIONS_LOCK:
        _sv = [dict(m) for m in list(SESSIONS.get(sid) or [])]
        _m = dict(SESS_META.get(sid) or {})
    if not sid or not _sv:
        return {"ok": False, "err": "unknown session", "sid": sid}

    def _red(v):
        if raw:
            return v
        try:
            if isinstance(v, str):
                return _redact_secrets(v)
            if isinstance(v, list):
                return [_red(x) for x in v]
            if isinstance(v, dict):
                return {str(k): _red(x) for k, x in v.items()}
        except Exception:
            pass
        return v

    _title = ""
    for _msg in _sv:
        if _msg.get("role") == "user":
            _title = str(_msg.get("content") or "")[:70]
            break
    _meta = {"ts": int(_m.get("ts") or 0), "n": len(_sv), "title": _redact_secrets(_title),
             "parent_sid": _m.get("parent_sid"), "fork_at": _m.get("fork_at"),
             "exported_at": int(time.time())}
    _fields = ("role", "content", "ts", "reasoning", "steps", "receipts", "model",
               "notes", "compact", "compact_info", "steer", "steer_id", "attachments")
    _sess = []
    for _msg in _sv:
        _r = {}
        for _k in _fields:
            if _k in _msg and _msg.get(_k) is not None:
                _r[_k] = _red(_msg.get(_k))
        if "content" not in _r:
            _r["content"] = ""
        _sess.append(_r)
    _meta_full = {
        "ts": int(_m.get("ts") or 0), "n": len(_sv),
        "name": _red(_m.get("name")) if _m.get("name") is not None else None,
        "plan": _red(_m.get("plan")) if _m.get("plan") is not None else None,
        "title": _red(_m.get("title")) if _m.get("title") is not None else None,
        "parent_sid": _m.get("parent_sid"), "fork_at": _m.get("fork_at"),
    }
    return {"ok": True, "sid": sid, "v": 2, "redacted": not bool(raw),
            "messages": [{"role": m.get("role"), "content": _redact_secrets(m.get("content")),
                          "ts": m.get("ts")} for m in _sv],
            "session": _sess, "meta": _meta, "meta_full": _meta_full}


