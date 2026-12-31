"""Extracted from gama_harness (gama_sc_p11_file); live harness context resolved at call time."""


def sc_p11_file(harness, t, raw=None):
    h = harness
    _SC_P11_EXPORT_RE = h._SC_P11_EXPORT_RE
    _SC_P11_MAIL_RE = h._SC_P11_MAIL_RE
    _SC_P11_READ_RE = h._SC_P11_READ_RE
    _re = h._re
    _sc_call = h._sc_call
    _sc_candidate = h._sc_candidate
    _sc_extract_path = h._sc_extract_path
    os = h.os
    if _SC_P11_EXPORT_RE.search(t):
        _sc_candidate("file_export", t)
        return None
    _m = _SC_P11_MAIL_RE.search(t)
    if _m:
        try:
            _n = max(1, min(int(_m.group(1)), 20))
        except Exception:
            _n = 5
        _q = ""
        _qm = _re.search(r"(?:od|sa|iz)\s+([a-z0-9._-]{3,})", t)
        if _qm:
            _q = _qm.group(1)
        try:
            _r = _sc_call("email_search", {"query": _q, "limit": _n, "since_days": 30})
        except Exception:
            return None
        if not isinstance(_r, dict) or _r.get("ok") is False:
            return None
        _res = _r.get("results") or []
        if not _res:
            return {"say": "No emails for query '%s' (last %d)." % (_q or "svi", _n),
                    "results": [], "query": _q}
        _lines = []
        for _it in _res[:_n]:
            if isinstance(_it, dict):
                _lines.append("- %s | %s | %s" % (str(_it.get("date") or "")[:20],
                                                  str(_it.get("from") or "")[:50],
                                                  str(_it.get("subject") or "")[:80]))
        return {"say": "**Zadnjih %d mailova%s:**\n%s" % (
            min(_n, len(_lines)), (" za '%s'" % _q) if _q else "", "\n".join(_lines)),
            "results": _res[:_n], "query": _q}
    _m = _SC_P11_READ_RE.match(t)
    if not _m:
        return None
    _verb = _m.group(1)
    _rest = _m.group(2).strip()
    _p = _sc_extract_path(_rest)
    if not _p:
        return None
    try:
        _is_dir = os.path.isdir(_p)
        _is_file = os.path.isfile(_p)
    except Exception:
        return None
    if _verb in ("listaj", "izlistaj"):
        if not _is_dir:
            return None
        try:
            _r = _sc_call("fs_glob", {"pattern": "*", "path": _p})
        except Exception:
            return None
        if not isinstance(_r, dict) or _r.get("ok") is False:
            return None
        _items = _r.get("paths") or _r.get("files") or _r.get("results") or _r.get("matches") or []
        if isinstance(_items, dict):
            _items = list(_items.keys())
        _items = [str(x) for x in _items][:50]
        return {"say": "Folder **%s** ima %d stavki:\n%s" % (
            _p, len(_items), "\n".join("- " + os.path.basename(x) for x in _items[:25])),
            "path": _p, "items": _items}
    if not _is_file:
        return None
    try:
        _lim = int(_re.search(r"(?:prvih|zadnjih)\s+(\d+)\s+linij", _rest).group(1))
    except Exception:
        _lim = 2000
    try:
        _r = _sc_call("fs_read", {"path": _p, "limit": _lim})
    except Exception:
        return None
    if not isinstance(_r, dict) or _r.get("ok") is False:
        return None
    _txt = str(_r.get("text") or "")[:4000]
    return {"say": "Pročitao sam %s (%s linija):\n```\n%s\n```" % (
        _r.get("path") or _p, _r.get("lines") or 0, _txt), "path": _p, "text": _txt}


