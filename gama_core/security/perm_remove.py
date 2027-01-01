"""Extracted from gama_harness (_perm_remove) into gama_core.security.perm_remove; live harness context resolved at call time."""


def _perm_remove(harness, sid, pattern="", scope="all"):
    """Remove pattern from session and/or project scope."""
    h = harness
    _PERM_LOCK = h._PERM_LOCK
    _PERM_SESS = h._PERM_SESS
    _perm_project = h._perm_project
    _perm_read_fs = h._perm_read_fs
    _perm_write_fs = h._perm_write_fs
    log = h.log
    try:
        _scope = str(scope or "all").strip().lower()
        _pat = str(pattern or "").strip()
        _removed = {"session": 0, "project": 0}
        if _pat and ":" not in _pat:
            return {"ok": False, "err": "format je tool:glob"}
        if _scope in ("all", "session"):
            with _PERM_LOCK:
                for _k in list(_PERM_SESS):
                    if str(sid or "") and _k[0] != str(sid or ""):
                        continue
                    if _pat and "%s:%s" % (_k[1], _k[2]) != _pat:
                        continue
                    _PERM_SESS.pop(_k, None)
                    _removed["session"] += 1
        if _scope in ("all", "project"):
            _proj = _perm_project()
            with _PERM_LOCK:
                _data = _perm_read_fs()
                _proj_d = (_data.get("projects") or {}).get(_proj) or {}
                _lst = _proj_d.get("patterns") if isinstance(_proj_d.get("patterns"), list) else []
                if _pat:
                    _new = [x for x in _lst if x != _pat]
                else:
                    _new = []
                _removed["project"] = len(_lst) - len(_new)
                if _removed["project"]:
                    _data.setdefault("projects", {})[_proj] = dict(_proj_d, patterns=_new)
                    _wok, _werr = _perm_write_fs(_data)
                    if not _wok:
                        return {"ok": False, "err": _werr}
        log("PERMISSIONS_ALLOW_V1: remove pattern=%s scope=%s %s" % (_pat or "*", _scope, _removed))
        return {"ok": True, "removed": _removed, "pattern": _pat, "scope": _scope}
    except Exception as e:
        return {"ok": False, "err": str(e)[:160]}

