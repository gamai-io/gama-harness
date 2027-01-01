"""Extracted from gama_harness (_perm_list) into gama_core.security.perm_list; live harness context resolved at call time."""


def _perm_list(harness, sid="", project=""):
    """List of session (this sid) and project patterns."""
    h = harness
    _PERM_FILE = h._PERM_FILE
    _PERM_LOCK = h._PERM_LOCK
    _PERM_SESS = h._PERM_SESS
    _PERM_SESS_TTL = h._PERM_SESS_TTL
    _perm_project = h._perm_project
    _perm_read_fs = h._perm_read_fs
    time = h.time
    try:
        _now = time.time()
        _sess = []
        with _PERM_LOCK:
            for _k, _ts in list(_PERM_SESS.items()):
                if (_now - _ts) > _PERM_SESS_TTL:
                    _PERM_SESS.pop(_k, None)
                    continue
                if str(sid or "") and _k[0] != str(sid or ""):
                    continue
                _sess.append({"pattern": "%s:%s" % (_k[1], _k[2]), "sid": _k[0], "ts": _ts,
                              "expires": _ts + _PERM_SESS_TTL})
        _proj = str(project or "") or _perm_project()
        _data = _perm_read_fs()
        _proj_pats = ((_data.get("projects") or {}).get(_proj) or {}).get("patterns") or []
        return {"ok": True, "session": _sess, "project": {"root": _proj, "patterns": _proj_pats},
                "file": _PERM_FILE, "ttl_s": int(_PERM_SESS_TTL)}
    except Exception as e:
        return {"ok": False, "err": str(e)[:160]}

