"""Extracted from gama_harness (gama_sess_edit_message); live harness context resolved at call time."""


def sess_edit_message(harness, sid, index, text, files=None):
    """EDIT_RESEND_V1: replace a user message content and drop everything after it (for edit-and-resend)."""
    h = harness
    HIST_MAX = h.HIST_MAX
    SESSIONS = h.SESSIONS
    SESSIONS_LOCK = h.SESSIONS_LOCK
    _redact_secrets = h._redact_secrets
    _rewind_load = h._rewind_load
    _rewind_save = h._rewind_save
    _sess_meta_save = h._sess_meta_save
    _sess_meta_touch = h._sess_meta_touch
    _sess_persist = h._sess_persist
    deque = h.deque
    json = h.json
    time = h.time
    sid = str(sid or "")
    if isinstance(index, bool):
        return {"ok": False, "err": "index must be an integer"}
    try:
        idx = int(index)
    except Exception:
        return {"ok": False, "err": "index must be an integer"}
    if not isinstance(text, str):
        return {"ok": False, "err": "text must be a string"}
    text = text.strip()
    if not text:
        return {"ok": False, "err": "text is required"}
    if len(text) > 100000:
        return {"ok": False, "err": "text too long (max 100000)"}
    with SESSIONS_LOCK:
        if not sid or sid not in SESSIONS:
            return {"ok": False, "err": "unknown session", "sid": sid}
        _msgs = list(SESSIONS.get(sid) or [])
    if idx < 0 or idx >= len(_msgs):
        return {"ok": False, "err": "index out of range", "index": idx, "count": len(_msgs)}
    _m0 = _msgs[idx]
    if not isinstance(_m0, dict) or str(_m0.get("role") or "") != "user":
        return {"ok": False, "err": "only user messages can be edited", "index": idx}
    import copy as _copy_e
    _nm = dict(_copy_e.deepcopy(_m0))
    _nm["content"] = text
    _nm["ts"] = int(time.time())
    _nm["edited"] = True
    if files is not None:
        if not isinstance(files, list) or len(files) > 8:
            return {"ok": False, "err": "files must be a list (max 8)"}
        _clean_f = []
        for _fx in files:
            if not isinstance(_fx, dict):
                continue
            _ff = {}
            for _fk in ("filename", "mime", "path"):
                if _fk in _fx and _fx.get(_fk) is not None:
                    _ff[_fk] = str(_fx.get(_fk))[:300]
            for _fk in ("is_image", "is_audio"):
                if _fk in _fx:
                    _ff[_fk] = bool(_fx.get(_fk))
            if _ff.get("filename"):
                _clean_f.append(_ff)
        _nm["attachments"] = _clean_f
    _new_msgs = list(_msgs[:idx]) + [_nm]
    _removed = len(_msgs) - len(_new_msgs)
    with SESSIONS_LOCK:
        SESSIONS[sid] = deque(_new_msgs, maxlen=HIST_MAX)
    try:
        with SESSIONS_LOCK:
            _sess_meta_touch(sid, ts=int(time.time()), n=len(_new_msgs))
        _sess_meta_save()
    except Exception:
        pass
    try:
        _sess_persist()
    except Exception:
        pass
    # EDIT_RESEND_REWIND_PRUNE_V1: drop rewind snapshots from the discarded tail branch
    try:
        _rrecs = _rewind_load(sid)
        if _rrecs:
            _rkeep = []
            for _rr in _rrecs:
                try:
                    _rml = int(_rr.get("messages_len") or 0)
                except Exception:
                    _rml = 0
                if _rml <= idx + 1:
                    _rkeep.append(_rr)
            if len(_rkeep) != len(_rrecs):
                _rewind_save(sid, _rkeep)
    except Exception:
        pass
    def _safe_msg_content(_c):
        if isinstance(_c, str):
            return _redact_secrets(_c)
        if _c is None:
            return ""
        try:
            return _redact_secrets(json.dumps(_c, ensure_ascii=False, default=str))[:4000]
        except Exception:
            return "[omitted]"
    return {"ok": True, "sid": sid, "index": idx, "count": len(_new_msgs), "removed": _removed,
            "message": {"role": "user", "content": _redact_secrets(text), "edited": True},
            "messages": [{"role": m.get("role"), "content": _safe_msg_content(m.get("content"))}
                         for m in _new_msgs]}


