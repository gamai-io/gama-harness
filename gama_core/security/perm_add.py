"""Extracted from gama_harness (_perm_add) into gama_core.security.perm_add; live harness context resolved at call time."""


def _perm_add(harness, sid, pattern, scope="session"):
    """Add pattern (scope session|project). Return dict for HTTP response."""
    h = harness
    _PERM_FILE = h._PERM_FILE
    _PERM_LOCK = h._PERM_LOCK
    _PERM_SESS = h._PERM_SESS
    _PERM_TOOL_FIELDS = h._PERM_TOOL_FIELDS
    _fs_ok = h._fs_ok
    _perm_dangerous = h._perm_dangerous
    _perm_pattern_valid = h._perm_pattern_valid
    _perm_project = h._perm_project
    _perm_read_fs = h._perm_read_fs
    _perm_write_fs = h._perm_write_fs
    log = h.log
    os = h.os
    time = h.time
    _ok, _err = _perm_pattern_valid(pattern)
    if not _ok:
        return {"ok": False, "err": _err}
    _pt, _pg = [x.strip() for x in str(pattern).split(":", 1)]
    _pt = _pt.lower()
    if _pt not in _PERM_TOOL_FIELDS:
        return {"ok": False, "err": "unknown tool '%s' (allowed: %s)" % (
            _pt, ", ".join(sorted(_PERM_TOOL_FIELDS)))}
    if _perm_dangerous(_pt, _pg):
        try:
            log("PERMISSIONS_ALLOW_V1: odbijeno '%s' (katastrofalna komanda)" % pattern, "warn")
        except Exception:
            pass
        return {"ok": False, "err": "PERMISSIONS_ALLOW: obrazac '%s' je katastrofalan (rm -rf / i sl.) — NIKAD se ne dozvoljava" % pattern}
    _scope = "project" if str(scope or "").strip().lower() == "project" else "session"
    _pat = "%s:%s" % (_pt, _pg)
    if _scope == "session":
        with _PERM_LOCK:
            _PERM_SESS[(str(sid or ""), _pt, _pg)] = time.time()
        log("PERMISSIONS_ALLOW_V1: session add %s sid=%s" % (_pat, str(sid or "")[:40]))
        return {"ok": True, "scope": "session", "pattern": _pat, "sid": str(sid or "")}
    _proj = _perm_project()
    _okp = _fs_ok(os.path.dirname(_PERM_FILE) or "~", create=True) or _fs_ok(_PERM_FILE, create=True)
    if not _okp:
        return {"ok": False, "err": "FS_ROOTS: %s is not in an allowed root" % _PERM_FILE}
    with _PERM_LOCK:
        _data = _perm_read_fs()
        _proj_d = _data.setdefault("projects", {}).setdefault(_proj, {"patterns": []})
        _lst = _proj_d.get("patterns") if isinstance(_proj_d.get("patterns"), list) else []
        if _pat not in _lst:
            _lst.append(_pat)
        _proj_d["patterns"] = _lst[-200:]
        _proj_d["ts"] = time.time()
        _wok, _werr = _perm_write_fs(_data)
        if not _wok:
            return {"ok": False, "err": _werr}
        _PERM_SESS.pop((str(sid or ""), _pt, _pg), None)
    log("PERMISSIONS_ALLOW_V1: project add %s project=%s" % (_pat, _proj))
    return {"ok": True, "scope": "project", "pattern": _pat, "project": _proj}

