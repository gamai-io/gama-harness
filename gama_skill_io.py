"""Extracted from gama_harness (gama_skill_io); live harness context resolved at call time."""


def nt8_skill_load(harness, args):
    """SKILL_LOAD_V1 (2026-10-22): pun SKILL.md (cap) + lista fajlova/assets. Reuse gama_skillmem."""
    h = harness
    os = h.os
    _a = args if isinstance(args, dict) else {}
    _name = str(_a.get("name") or "").strip()
    _q = str(_a.get("query") or _a.get("q") or _name).strip()
    if not _q:
        return {"ok": False, "err": "name ili query je obavezan"}
    try:
        import gama_skillmem as _SM8
    except Exception as _e:
        return {"ok": False, "err": "skillmem: %s" % str(_e)[:120]}
    _path, _nm, _matches = "", _name, []
    # SKILL_LOAD_SAFE_V1 (2026-12-15, deep audit): sprijeci path traversal (name="../../x") i
    # reading SKILL.md outside allowed skill roots (including symlink escape).
    def _skill_roots():
        _rs = []
        try:
            _rs += list(_SM8._skill_dirs() or [])
        except Exception:
            pass
        try:
            _rs.append(str(getattr(_SM8, "SKILLS_DIR", "") or ""))
        except Exception:
            pass
        _out = []
        for _r in _rs:
            try:
                if _r and os.path.isdir(_r):
                    _rp = os.path.realpath(_r)
                    if _rp not in _out:
                        _out.append(_rp)
            except Exception:
                pass
        return _out
    def _skill_path_ok(_p):
        try:
            _rp = os.path.realpath(str(_p))
            if os.path.basename(_rp) != "SKILL.md" or not os.path.isfile(_rp):
                return False
            return any(_rp == _r or _rp.startswith(_r.rstrip("/") + "/") for _r in _skill_roots())
        except Exception:
            return False
    if _name:
        if ("/" in _name or "\\" in _name or ".." in _name or "\x00" in _name or len(_name) > 128):
            return {"ok": False, "err": "neispravan naziv skilla", "name": _name[:80]}
    if _name:
        try:
            _p0 = os.path.join(str(getattr(_SM8, "SKILLS_DIR", "") or ""), _name, "SKILL.md")
            if os.path.isfile(_p0) and _skill_path_ok(_p0):
                _path, _nm = os.path.realpath(_p0), _name
        except Exception:
            pass
    if not _path:
        try:
            _matches = _SM8.skill_best(_q, k=5) or []
        except Exception:
            _matches = []
        for _it in _matches:
            _n = str(_it.get("name") or "").strip()
            _p = str(_it.get("path") or "")
            if _name and _n.lower() != _name.lower():
                continue
            if _p and os.path.isfile(_p) and _skill_path_ok(_p):
                _path, _nm = os.path.realpath(_p), _n
                break
        if not _path and _matches:
            _p = str(_matches[0].get("path") or "")
            if _p and os.path.isfile(_p) and _skill_path_ok(_p):
                _path, _nm = os.path.realpath(_p), str(_matches[0].get("name") or "")
    if not _path:
        return {"ok": False, "err": "skill not found", "query": _q,
                "matches": [str(m.get("name") or "") for m in _matches][:5]}
    try:
        with open(_path, "r", encoding="utf-8", errors="replace") as _f:
            _body = _f.read()
    except Exception as _e:
        return {"ok": False, "err": "read: %s" % str(_e)[:120], "path": _path}
    try:
        _cap = max(1000, min(40000, int(_a.get("max_chars") or 12000)))
    except Exception:
        _cap = 12000
    _root = os.path.dirname(_path)
    _files, _seen = [], set()
    try:
        for _dp, _dn, _fn in os.walk(_root):
            _dn[:] = [d for d in _dn if d not in (".git", "__pycache__", "node_modules", ".venv")]
            for _f in sorted(_fn):
                _fp = os.path.join(_dp, _f)
                if _fp in _seen:
                    continue
                _seen.add(_fp)
                try:
                    _sz = os.path.getsize(_fp)
                except Exception:
                    _sz = 0
                _files.append({"path": os.path.relpath(_fp, _root), "size": _sz})
                if len(_files) >= 200:
                    break
            if len(_files) >= 200:
                break
    except Exception:
        pass
    return {"ok": True, "name": _nm, "path": _path, "chars": len(_body),
            "truncated": len(_body) > _cap, "content": _body[:_cap],
            "files": _files, "file_count": len(_files),
            "matches": [str(m.get("name") or "") for m in _matches][:5]}


