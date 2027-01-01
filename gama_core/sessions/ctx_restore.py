"""Extracted from gama_harness (_ctx_restore) into gama_core.sessions.ctx_restore; live harness context resolved at call time."""


def _ctx_restore(harness, sid, n=40):
    """CTX_RESTORE_V1: restore into the session the last n archived messages (after the summary)."""
    h = harness
    _compact_archive_read = h._compact_archive_read
    _sess_deque = h._sess_deque
    _sess_persist = h._sess_persist
    log = h.log
    try:
        _s = str(sid or "")
        if not _s:
            return {"ok": False, "err": "sid is required"}
        _rows = _compact_archive_read(_s, n)
        if not _rows:
            return {"ok": False, "err": "no archived messages for that sid"}
        _d = _sess_deque(_s)
        _tail = [{"role": x["role"], "content": x["content"][:8000]} for x in _rows
                 if str(x.get("content") or "").strip()]
        _sum = None
        if _d and isinstance(_d[0], dict) and str(_d[0].get("content") or "").startswith("SAZETAK"):
            _sum = _d.popleft()
        _rest = list(_d)
        _d.clear()
        if _sum:
            _d.append(_sum)
        for _m in _tail:
            _d.append(_m)
        for _m in _rest:
            _d.append(_m)
        try:
            _sess_persist()
        except Exception:
            pass
        log("CTX_RESTORE_V1 sid=%s vraceno=%d ukupno=%d" % (_s[:30], len(_tail), len(_d)))
        return {"ok": True, "restored": len(_tail), "total": len(_d), "summary": bool(_sum)}
    except Exception as _e:
        return {"ok": False, "err": "ctx_restore: %s" % str(_e)[:160]}

