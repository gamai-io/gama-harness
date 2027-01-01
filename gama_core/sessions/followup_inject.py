"""Extracted from gama_harness (_followup_inject) into gama_core.sessions.followup_inject; live harness context resolved at call time."""


def _followup_inject(harness, sid, text):
    """A short follow-up without a path gets the ACTIVE DIR/FILE from the session (FOLLOWUP_DIR_V1)."""
    h = harness
    _SESS_DIR = h._SESS_DIR
    _SESS_FILES = h._SESS_FILES
    _re = h._re
    log = h.log
    os = h.os
    try:
        _t = str(text or "")
        if len(_t.split()) > 25:
            return _t
        if _re.search(r"(/[\w./@+-]+\.[A-Za-z0-9]{1,8})", _t):
            return _t
        _rel = _re.findall(r"(?<![\w/.-])([\w.-]+\.[A-Za-z0-9]{1,8})\b", _t)
        if not _rel and not _re.search(r"(?i)\b(obri[sš]i|dodaj|ukloni|izmijeni|izmeni|promijeni|preimenuj|premjesti|"
                                       r"upi[sš]i|promeni|remove|delete|add|change|edit|rename|replace|stavi|umjesto|"
                                       r"napravi|napis|kreiraj|izradi|dopuni|vrati|vracaj|restore|recreate)\b", _t):
            return _t
        _dir = str(_SESS_DIR.get(str(sid or "default")) or "")
        _fs = _SESS_FILES.get(str(sid or "default")) or []
        _ex = [p for p in reversed(_fs) if os.path.exists(p)]
        _pick = "" if _rel else (_ex[0] if _ex else "")
        if _rel:
            _w0 = _rel[0]
            for _p in _ex:
                if os.path.basename(_p) == _w0:
                    _pick = _p
                    break
        if not _dir and _pick:
            _dir = os.path.dirname(_pick)
        if not _dir:
            return _t
        _pre = ["AKTIVNI DIR (iz prethodne poruke): %s" % _dir]
        if _pick:
            _pre.append("AKTIVNI FAJL (iz prethodne poruke): %s" % _pick)
        log("SESSION_FOLLOWUP_ROUTE_V1: sid=%s dir=%s fajl=%s" % (str(sid)[:30], _dir, _pick))
        return "\n".join(_pre) + "\n" + _t
    except Exception:
        return str(text or "")

