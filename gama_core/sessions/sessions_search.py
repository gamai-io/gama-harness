"""Extracted from gama_harness (_sessions_search) into gama_core.sessions.sessions_search; live harness context resolved at call time."""
import json


def _msg_text(m):
    if not isinstance(m, dict):
        return ""
    c = m.get("content")
    if isinstance(c, (dict, list)):
        try:
            c = json.dumps(c, ensure_ascii=False, default=str)
        except Exception:
            c = str(c)
    if not isinstance(c, str):
        c = str(c or "")
    return c


def _make_snippet(content, query, width=80):
    txt = str(content or "").replace("\n", " ")
    q = str(query or "").strip()
    if not txt:
        return ""
    pos = txt.lower().find(q.lower()) if q else -1
    if pos < 0:
        for tok in q.lower().split():
            if len(tok) >= 2:
                pos = txt.lower().find(tok)
                if pos >= 0:
                    break
    if pos < 0:
        snip = txt[: width * 2]
        return (snip + ("..." if len(txt) > len(snip) else ""))[:400]
    start = max(0, pos - width)
    end = min(len(txt), pos + len(q) + width)
    return (("..." if start else "") + txt[start:end] + ("..." if end < len(txt) else ""))[:400]


def _sessions_search(harness, q="", is_loopback=True, token=""):
    """GET /sessions/search: filtrira po sid/name/title/last (max 50), plus FTS message hits."""
    h = harness
    _SESS_SEARCH_MAX = h._SESS_SEARCH_MAX
    _sessions_rows = h._sessions_rows
    _q = str(q or "").strip().lower()
    if not _q:
        return {"ok": True, "q": "", "count": 0, "sessions": []}
    _rows = _sessions_rows(is_loopback, token)
    _fts_used = False
    _extra_hits = []
    _fts_sids = set()
    try:
        _gm = getattr(h, "_sess_store_mod", None)
        _ss = _gm() if callable(_gm) else _gm
        if _ss is not None and callable(getattr(_ss, "sqlite_enabled", None)) \
                and callable(getattr(_ss, "search_sessions", None)) and _ss.sqlite_enabled():
            _allow = {str(_r.get("sid") or ""): _r for _r in _rows if isinstance(_r, dict)}
            _limit = max(1, int(_SESS_SEARCH_MAX))
            try:
                _res = _ss.search_sessions(str(q or ""), limit=_limit, allowed_sids=set(_allow))
            except TypeError:  # compatibility with older store module
                _res = _ss.search_sessions(str(q or ""), limit=_limit)
            if isinstance(_res, list):
                _fts_used = True
                _red = getattr(h, "_redact_secrets", None)
                _msg_cache = {}
                for _h in _res:
                    if not isinstance(_h, dict):
                        continue
                    _sid = str(_h.get("sid") or "")
                    if _sid not in _allow:
                        continue
                    try:
                        _mi = int(_h.get("msg_idx") or 0)
                    except Exception:
                        _mi = 0
                    _full = None
                    if _sid in _msg_cache:
                        _msgs = _msg_cache[_sid]
                    else:
                        _msgs = None
                        _loader = getattr(_ss, "load_session", None)
                        if callable(_loader):
                            try:
                                _msgs = _loader(_sid)
                            except Exception:
                                _msgs = None
                        _msg_cache[_sid] = _msgs
                    if isinstance(_msgs, list) and 0 <= _mi < len(_msgs):
                        _full = _msg_text(_msgs[_mi])
                    if _full is not None:
                        if callable(_red):
                            try:
                                _full = _red(_full)
                            except Exception:
                                continue  # never leak an unredacted snippet
                        _sn = _make_snippet(_full, q)
                    else:
                        # Store could not provide the full message: redact the snippet
                        # as a fallback, and drop the hit if redaction fails.
                        _sn = str(_h.get("snippet") or "")
                        if callable(_red):
                            try:
                                _sn = _red(_sn)
                            except Exception:
                                continue
                    _extra_hits.append({"sid": _sid, "msg_idx": _mi,
                                        "role": str(_h.get("role") or ""),
                                        "snippet": str(_sn)[:400],
                                        "source": str(_h.get("source") or "fts")})
                    _fts_sids.add(_sid)
    except Exception:
        _fts_used = False
        _extra_hits = []
        _fts_sids = set()
    if _fts_used:
        _hits = []
        _seen = set()
        for _r in _rows:
            _sid = str(_r.get("sid") or "")
            _hay = " ".join((_sid, str(_r.get("name") or ""),
                             str(_r.get("title") or ""), str(_r.get("last") or ""))).lower()
            if (_q in _hay or _sid in _fts_sids) and _sid not in _seen:
                _seen.add(_sid)
                _hits.append(_r)
                if len(_hits) >= _SESS_SEARCH_MAX:
                    break
        _extra_hits = [x for x in _extra_hits if str(x.get("sid") or "") in _seen]
        return {"ok": True, "q": _q, "count": len(_hits), "sessions": _hits,
                "hits": _extra_hits[:int(_SESS_SEARCH_MAX)],
                "match": ("fts+metadata" if _extra_hits else "metadata")}
    _hits = []
    for _r in _rows:
        _hay = " ".join((str(_r.get("sid") or ""), str(_r.get("name") or ""),
                         str(_r.get("title") or ""), str(_r.get("last") or ""))).lower()
        if _q in _hay:
            _hits.append(_r)
            if len(_hits) >= _SESS_SEARCH_MAX:
                break
    return {"ok": True, "q": _q, "count": len(_hits), "sessions": _hits}
