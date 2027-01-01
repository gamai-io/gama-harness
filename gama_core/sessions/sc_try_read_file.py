"""Extracted from gama_harness (_sc_try_read_file) into gama_core.sessions.sc_try_read_file; live harness context resolved at call time."""


def _sc_try_read_file(harness, text):
    h = harness
    _re = h._re
    _sc_call = h._sc_call
    _sc_hit = h._sc_hit
    os = h.os
    _m = _re.match(r'^\s*(?:procitaj|pročitaj|read|otvori)\s+(?:fajl\s+|file\s+)?'
                   r'["\'`]?([^\s"\'`]+)["\'`]?\s*[?!.]*\s*$', str(text or ""), _re.I)
    if not _m:
        return None
    _p = os.path.expanduser(_m.group(1).strip())
    if not _p or len(_p) > 500:
        return None
    if not (_re.match(r'^(?:/|~|\.{1,2}/|[A-Za-z]:[\\/]|\\\\/)', _p)
            or _re.search(r'\.[A-Za-z0-9]{1,8}$', _p)):
        return None
    try:
        if not os.path.isfile(_p):
            return None
    except Exception:
        return None
    _r = _sc_call("fs_read", {"path": _p})
    if not isinstance(_r, dict) or _r.get("ok") is False:
        return None
    return _sc_hit("read_file", {"say": "Pročitao sam %s (%s linija)." % (
        _r.get("path") or _p, _r.get("lines") or 0),
        "path": _r.get("path") or _p, "lines": _r.get("lines"), "text": _r.get("text")})

