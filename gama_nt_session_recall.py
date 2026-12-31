"""Extracted from gama_harness (gama_nt_session_recall); live harness context resolved at call time."""


def nt_session_recall(harness, args):
    """NATIVE_TOOLS_2_V1: search message text in _sessions.json -> {sid, ts, snippet}."""
    h = harness
    SESSION_FILE = h.SESSION_FILE
    SESS_META = h.SESS_META
    _CUR_SID_V = h._CUR_SID_V
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _conv_mem_recall_hits = h._conv_mem_recall_hits
    _is_owner_token = h._is_owner_token
    _nt_iso = h._nt_iso
    _re = h._re
    _sess_can_access = h._sess_can_access
    _sess_meta_load = h._sess_meta_load
    _token_admin_ok = h._token_admin_ok
    json = h.json
    os = h.os
    _q = str(args.get("query") or "").strip()
    if not _q:
        return {"ok": False, "err": "query je obavezan"}
    try:
        _lim = max(1, min(int(args.get("limit") or 5), 50))
    except Exception:
        _lim = 5
    _sid_f = str(args.get("sid") or "").strip()
    if not os.path.exists(SESSION_FILE):
        return {"ok": False, "err": "no _sessions.json"}
    try:
        with open(SESSION_FILE, "r", encoding="utf-8", errors="replace") as _f:
            _data = json.load(_f) or {}
    except Exception as _e:
        return {"ok": False, "err": "sessions read: %s" % str(_e)[:160]}
    try:
        _sess_meta_load()
    except Exception:
        pass
    _toks = [t for t in _re.split(r"[^0-9A-Za-z\u00C0-\u024F]+", _q.lower()) if len(t) >= 2]
    if not _toks:
        _toks = [_q.lower()]
    _hits = []
    try:
        _sids = list((_data or {}).items())
    except Exception:
        _sids = []
    try:  # SESSION_RECALL_SCOPE_V1: never leak sessions the caller cannot access
        _rtok = str(_CUR_TOKEN_V.get() or "")
        _rcur = str(_CUR_SID_V.get() or "")
        _rall = bool(_rtok and (_token_admin_ok(_rtok) or _is_owner_token(_rtok)))
    except Exception:
        _rtok, _rcur, _rall = "", "", False
    for _sid, _msgs in _sids:
        if _sid_f and _sid_f not in str(_sid):
            continue
        if not _rall:
            try:
                if not (_rcur and str(_sid) == _rcur) and not (_rtok and _sess_can_access(str(_sid), _rtok, False)):
                    continue
            except Exception:
                continue
        if not isinstance(_msgs, list):
            continue
        for _i, _m in enumerate(_msgs[-400:]):
            try:
                _c = _m.get("content") if isinstance(_m, dict) else str(_m)
            except Exception:
                continue
            if isinstance(_c, list):
                _c = " ".join(str((x or {}).get("text") or "") for x in _c if isinstance(x, dict)) or str(_c)
            _c = str(_c or "")
            if not _c:
                continue
            _low = _c.lower()
            _score = sum(1 for t in _toks if t in _low)
            if not _score:
                continue
            _pos = -1
            for t in _toks:
                _pos = _low.find(t)
                if _pos >= 0:
                    break
            _a0 = max(0, _pos - 90)
            _snip = _re.sub(r"\s+", " ", _c[_a0:_a0 + 320]).strip()
            if _a0 > 0:
                _snip = "..." + _snip
            if _a0 + 320 < len(_c):
                _snip = _snip + "..."
            _meta = SESS_META.get(str(_sid)) if isinstance(SESS_META, dict) else None
            _ts = ""
            if isinstance(_meta, dict):
                _ts = str(_meta.get("ts") or _meta.get("updated") or "")
            if not _ts and isinstance(_m, dict):
                _ts = str(_m.get("ts") or _m.get("time") or "")
            try:
                if _ts and _re.match(r"^[0-9]{9,13}$", str(_ts)):
                    _ts = _nt_iso(float(str(_ts)[:13]) / (1000.0 if len(str(_ts)) >= 13 else 1.0))
            except Exception:
                pass
            _hits.append({"sid": str(_sid), "ts": _ts, "role": (_m.get("role") if isinstance(_m, dict) else ""),
                          "score": _score, "snippet": _snip[:400]})
    try:  # CONV_RECALL_ARCHIVE_V1: include old/pruned conversations from durable archive
        _arch = _conv_mem_recall_hits(_q, _sid_f, _lim, tok=_rtok, cur_sid=_rcur)
        if _arch:
            _seen_h = {(str(x.get("sid") or ""), str(x.get("snippet") or "")[:120]) for x in _hits}
            for _h in _arch:
                _hk = (str(_h.get("sid") or ""), str(_h.get("snippet") or "")[:120])
                if _hk not in _seen_h:
                    _seen_h.add(_hk)
                    _hits.append(_h)
    except Exception:
        pass
    _hits.sort(key=lambda x: x.get("score", 0), reverse=True)
    return {"ok": True, "query": _q, "tokens": _toks, "count": len(_hits),
            "hits": _hits[:_lim], "scanned_sessions": len(_sids), "archive": True}


