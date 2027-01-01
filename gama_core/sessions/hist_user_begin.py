"""Extracted from gama_harness (_hist_user_begin) into gama_core.sessions.hist_user_begin; live harness context resolved at call time."""


def _hist_user_begin(harness, sid, utext, attachments=None):
    """LIVE_TURN_HISTORY_V1: persist the user's prompt at turn start so /session, fork and
    concurrent tabs see the live conversation/context before the assistant answer exists.
    ATTACH_HISTORY_V1 (2026-12-24): persist compact attachment metadata (filename/path/type)."""
    h = harness
    HIST_MSG_MAX = h.HIST_MSG_MAX
    SESSIONS_LOCK = h.SESSIONS_LOCK
    _hist_sig = h._hist_sig
    _secret_scrub = h._secret_scrub
    _sess_deque = h._sess_deque
    _sess_meta_touch = h._sess_meta_touch
    _sess_persist = h._sess_persist
    time = h.time
    try:
        if not str(sid or "").strip():
            return
        _u = _secret_scrub(str(utext or "").strip())
        if not _u or _u.lower().startswith("/clear"):
            return
        _atts = []
        for _a in (attachments or [])[:8]:
            if isinstance(_a, dict) and _a.get("filename"):
                _atts.append({"filename": _secret_scrub(str(_a.get("filename")))[:200],
                              "path": _secret_scrub(str(_a.get("path") or ""))[:500],
                              "is_image": bool(_a.get("is_image")), "is_audio": bool(_a.get("is_audio")),
                              "mime": str(_a.get("mime") or "")[:100]})
        d = _sess_deque(sid)
        msgs = list(d)
        if msgs and str(msgs[-1].get("role") or "") == "user" and _hist_sig(msgs[-1].get("content")) == _hist_sig(_u):
            if _atts:
                try:
                    msgs[-1]["attachments"] = _atts
                except Exception:
                    pass
            return
        _um = {"role": "user", "content": str(_u)[:HIST_MSG_MAX]}
        if _atts:
            _um["attachments"] = _atts
        d.append(_um)
        try:
            with SESSIONS_LOCK:
                _sess_meta_touch(sid, ts=int(time.time()), n=len(msgs) + 1)
        except Exception:
            pass
        try:
            _sess_persist()
        except Exception:
            pass
    except Exception:
        pass

