"""Extracted from gama_harness (gama_deps_scan); live harness context resolved at call time."""


def deps_scan(harness, args):
    """DEPS_SCAN_V1: OSV.dev check of pinned packages (requirements.txt / package.json)."""
    h = harness
    WORKDIR = h.WORKDIR
    _fs_deny_name = h._fs_deny_name
    _nt_in_roots = h._nt_in_roots
    _re = h._re
    json = h.json
    os = h.os
    requests = h.requests
    time = h.time
    a = args or {}
    path = str(a.get("path") or WORKDIR)
    rp = _nt_in_roots(path)
    if not rp or _fs_deny_name(rp):
        return {"ok": False, "err": "path not allowed: %s" % path[:200]}
    files = []
    if os.path.isfile(rp):
        files = [rp]
    elif os.path.isdir(rp):
        for _n in ("requirements.txt", "package.json"):
            _p = os.path.join(rp, _n)
            if os.path.isfile(_p):
                files.append(_p)
    pkgs = []
    for _f in files:
        try:
            _txt = open(_f, encoding="utf-8", errors="replace").read()
        except Exception:
            continue
        _base = os.path.basename(_f).lower()
        if _base.startswith("requirements"):
            for _ln in _txt.splitlines():
                _m = _re.match(r"^\s*([A-Za-z0-9_.\-]+)\s*==\s*([0-9][^\s;#]*)", _ln)
                if _m:
                    pkgs.append((_m.group(1), _m.group(2), "PyPI", _f))
        elif _base == "package.json":
            try:
                _d = json.loads(_txt)
            except Exception:
                continue
            for _sec in ("dependencies", "devDependencies"):
                for _n, _v in (_d.get(_sec) or {}).items():
                    _vv = _re.match(r"[0-9]+\.[0-9]+\.[0-9]+", str(_v).lstrip("^~>=< "))
                    if _vv:
                        pkgs.append((str(_n), _vv.group(0), "npm", _f))
    _seen = set()
    _uniq = []
    for _pk in pkgs:
        if _pk[:3] in _seen:
            continue
        _seen.add(_pk[:3])
        _uniq.append(_pk)
    pkgs = _uniq[:50]
    if not pkgs:
        return {"ok": False, "err": "no pinned packages (requirements.txt with == or package.json with x.y.z)"}
    vulns, errors = [], []
    _dead = time.monotonic() + 90
    _sess = requests.Session()
    try:
        _sess.trust_env = False
    except Exception:
        pass
    for _name, _ver, _eco, _src in pkgs:
        if time.monotonic() > _dead:
            errors.append("deadline 90s: prekinuto")
            break
        try:
            _q = _sess.post("https://api.osv.dev/v1/query",
                               json={"package": {"name": _name, "ecosystem": _eco}, "version": _ver},
                               timeout=(3, 4), allow_redirects=False)
            if _q.status_code != 200:
                errors.append("%s: HTTP %s" % (_name, _q.status_code))
                continue
            for _v in (_q.json().get("vulns") or []):
                _sev = ""
                try:
                    _sev = str((_v.get("database_specific") or {}).get("severity") or "")
                except Exception:
                    pass
                vulns.append({"package": _name, "version": _ver, "ecosystem": _eco,
                              "id": _v.get("id"), "summary": str(_v.get("summary") or "")[:200],
                              "severity": _sev,
                              "url": "https://osv.dev/vulnerability/" + str(_v.get("id"))})
        except Exception as e:
            errors.append("%s: %s" % (_name, str(e)[:80]))
    return {"ok": True, "scanned": len(pkgs), "files": files, "count": len(vulns),
            "vulnerabilities": vulns, "errors": errors[:10]}


