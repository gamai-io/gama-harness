"""Extracted from gama_harness (_perm_check) into gama_core.security.perm_check; live harness context resolved at call time."""


def _perm_check(harness, sid, tool, args):
    """True + matched pattern if the tool is allowed by the allow-list (session then project)."""
    h = harness
    _PERM_LOCK = h._PERM_LOCK
    _PERM_SESS = h._PERM_SESS
    _PERM_SESS_TTL = h._PERM_SESS_TTL
    _perm_candidates = h._perm_candidates
    _perm_dangerous = h._perm_dangerous
    _perm_match = h._perm_match
    _perm_project = h._perm_project
    _perm_read_fs = h._perm_read_fs
    time = h.time
    try:
        _t = str(tool or "").strip().lower()
        _cands = _perm_candidates(_t, args)
        if not _cands:
            return False, ""
        _now = time.time()
        with _PERM_LOCK:
            for _k in [k for k, v in _PERM_SESS.items() if (_now - v) > _PERM_SESS_TTL]:
                _PERM_SESS.pop(_k, None)
            for _pat in list(_PERM_SESS):
                _ps, _pt2, _pg = _pat
                if _ps != str(sid or "") or _pt2 != _t:
                    continue
                if _perm_dangerous(_t, _pg):
                    continue
                for _c in _cands:
                    if _perm_match("%s:%s" % (_pt2, _pg), _t, _c):
                        return True, "%s:%s" % (_pt2, _pg)
        _proj = _perm_project()
        _data = _perm_read_fs()
        _pats = ((_data.get("projects") or {}).get(_proj) or {}).get("patterns") or []
        for _pat in _pats:
            if not isinstance(_pat, str):
                continue
            if not _perm_match(_pat, _t, _cands[0]) and not any(_perm_match(_pat, _t, c) for c in _cands[1:]):
                continue
            _g = _pat.split(":", 1)[1] if ":" in _pat else ""
            if _perm_dangerous(_t, _g):
                continue
            return True, _pat
        return False, ""
    except Exception:
        return False, ""

