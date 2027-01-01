"""Extracted from gama_harness (_sessions_search) into gama_core.sessions.sessions_search; live harness context resolved at call time."""


def _sessions_search(harness, q="", is_loopback=True, token=""):
    """GET /sessions/search: filtrira po sid/name/title/last (max 50)."""
    h = harness
    _SESS_SEARCH_MAX = h._SESS_SEARCH_MAX
    _sessions_rows = h._sessions_rows
    _q = str(q or "").strip().lower()
    if not _q:
        return {"ok": True, "q": "", "count": 0, "sessions": []}
    _rows = _sessions_rows(is_loopback, token)
    _hits = []
    for _r in _rows:
        _hay = " ".join((str(_r.get("sid") or ""), str(_r.get("name") or ""),
                         str(_r.get("title") or ""), str(_r.get("last") or ""))).lower()
        if _q in _hay:
            _hits.append(_r)
            if len(_hits) >= _SESS_SEARCH_MAX:
                break
    return {"ok": True, "q": _q, "count": len(_hits), "sessions": _hits}

