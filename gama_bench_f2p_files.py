"""Extracted from gama_harness (gama_bench_f2p_files); live harness context resolved at call time."""


def bench_f2p_files(harness, inst, proj, limit=3):
    """Returns (rel_test_file, test_func_or_empty) pairs for the FAIL_TO_PASS of the given task."""
    h = harness
    _F2P_RES_CACHE = h._F2P_RES_CACHE
    _bench_tasks_path = h._bench_tasks_path
    json = h.json
    os = h.os
    re = h.re
    try:
        if not inst:
            return []
        _key = (inst, os.path.abspath(proj))
        if _key in _F2P_RES_CACHE:
            return _F2P_RES_CACHE[_key]
        _bt = _bench_tasks_path()
        _raw = []
        if os.path.isfile(_bt):
            for _t in json.load(open(_bt, encoding="utf-8")):
                if _t.get("instance_id") == inst:
                    _f = _t.get("FAIL_TO_PASS") or "[]"
                    try:
                        _raw = json.loads(_f) if isinstance(_f, str) else list(_f)
                    except Exception:
                        _raw = []
                    break
        _out = []
        _skip = {".git", ".venv", "venv", "node_modules", "__pycache__", "build", "dist",
                 "research", "_changes", "site-packages"}
        for _x in _raw[:8]:
            _x = str(_x or "").strip()
            if not _x:
                continue
            _rel, _fn = "", ""
            if "::" in _x:
                _rel = _x.split("::")[0]
                _fn = _x.split("::")[-1].split("[")[0]
            else:
                import re as _re_f
                _m = _re_f.match(r"^\s*([\w.]+)\s+\(([\w.]+)\)\s*$", _x)   # django
                if _m:
                    _fn, _mod = _m.group(1), _m.group(2)
                    _mods = [_mod]
                    if "." in _mod:
                        _mods.insert(0, ".".join(_mod.split(".")[:-1]))
                    for _mo in _mods:
                        _base = _mo.replace(".", "/") + ".py"
                        for _cand in (os.path.join("tests", _base), _base):
                            if os.path.isfile(os.path.join(proj, _cand)):
                                _rel = _cand
                                break
                        if _rel:
                            break
                elif re.match(r"^[A-Za-z_][\w.]{2,120}$", _x):
                    _fn = _x
                    _pat = re.compile(r"(?m)^\s*(?:async\s+)?def\s+%s\s*\(" % re.escape(_x))
                    _seen = 0
                    for _root, _dirs, _files in os.walk(proj):
                        _dirs[:] = [dd for dd in _dirs if dd not in _skip and not dd.startswith(".")]
                        for _f in _files:
                            if not (_f.startswith("test_") or _f.endswith("_test.py")):
                                continue
                            _p = os.path.join(_root, _f)
                            try:
                                if _pat.search(open(_p, encoding="utf-8", errors="replace").read()):
                                    _rel = os.path.relpath(_p, proj)
                                    break
                            except Exception:
                                continue
                            _seen += 1
                            if _seen > 4000:
                                break
                        if _rel or _seen > 4000:
                            break
            if _rel and _rel not in [o[0] for o in _out]:
                _out.append((_rel, _fn))
            if len(_out) >= limit:
                break
        _F2P_RES_CACHE[_key] = _out
        return _out
    except Exception:
        return []


