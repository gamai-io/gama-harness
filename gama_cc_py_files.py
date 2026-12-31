"""Extracted from gama_harness (gama_cc_py_files); live harness context resolved at call time."""


def cc_py_files(harness, sid, out, since=None):
    h = harness
    _CC_WRITE_TOOLS = h._CC_WRITE_TOOLS
    _artifacts_for = h._artifacts_for
    _ct_list = h._ct_list
    _last_file_for = h._last_file_for
    _re = h._re
    os = h.os
    _hard, _soft = [], []
    for _t in (out.get("trajectory") or []):
        if not isinstance(_t, dict) or str(_t.get("tool") or "") not in _CC_WRITE_TOOLS:
            continue
        _ar = _t.get("args") if isinstance(_t.get("args"), dict) else {}
        _rs = _t.get("result") if isinstance(_t.get("result"), dict) else {}
        for _v in (_t.get("file"), _t.get("path"), _rs.get("file"), _rs.get("path"), _rs.get("local"),
                   _ar.get("path"), _ar.get("file")):
            if isinstance(_v, str) and _v.lower().endswith(".py"):
                _hard.append(_v)
        for _f in (_ar.get("files") or []):
            if isinstance(_f, dict) and isinstance(_f.get("path"), str) and _f["path"].lower().endswith(".py"):
                _hard.append(_f["path"])
    for _t in (out.get("trajectory") or []):
        if not isinstance(_t, dict) or str(_t.get("tool") or "") not in (
                "run", "shell", "bash", "exec", "gamashell", "sandbox_shell"):
            continue
        _ar = _t.get("args") if isinstance(_t.get("args"), dict) else {}
        _cmd = str(_ar.get("cmd") or _ar.get("command") or "")
        _cwd = str(_ar.get("cwd") or out.get("cwd") or "")
        for _m in _re.finditer(r"(?:>>?|tee\s+(?:-a\s+)?)\s*([^\s;&|<>]+\.py)", _cmd):
            _p = _m.group(1)
            if not os.path.isabs(_p) and _cwd:
                _p = os.path.join(_cwd, _p)
            _hard.append(_p)
    try:
        for _it in (_ct_list(limit=100).get("changes") or []):
            if str(_it.get("sid") or "") == str(sid or ""):
                for _p in (_it.get("files") or []):
                    if str(_p).lower().endswith(".py"):
                        _soft.append(_p)
    except Exception:
        pass
    try:
        for _a in _artifacts_for(sid):
            _p = str(_a.get("path") or "")
            if _p.lower().endswith(".py"):
                _soft.append(_p)
    except Exception:
        pass
    _lf = _last_file_for(sid)
    if isinstance(_lf, str) and _lf.lower().endswith(".py"):
        _soft.append(_lf)

    def _uniq(paths, hard):
        _seen, _res = set(), []
        for _p in paths:
            try:
                _rp = os.path.realpath(str(_p))
            except Exception:
                continue
            if _rp in _seen or not os.path.isfile(_rp):
                continue
            if not hard and since is not None:
                try:
                    if os.path.getmtime(_rp) < float(since) - 2:
                        continue
                except Exception:
                    pass
            _seen.add(_rp)
            _res.append(_rp)
        try:
            _res.sort(key=lambda p: os.path.getmtime(p))
        except Exception:
            pass
        return _res

    _r = _uniq(_hard, True)
    if _r:
        return _r
    return _uniq(_soft, False)


