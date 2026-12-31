"""Extracted from gama_harness (gama_code_search); live harness context resolved at call time."""


def code_search(harness, args):
    """CODE_SEARCH_V1: find a symbol or file in the project (index, without reading the whole repo)."""
    h = harness
    _code_index_build = h._code_index_build
    os = h.os
    try:
        _q = str((args or {}).get("query") or "").strip()
        if not _q:
            return {"ok": False, "err": "no query"}
        _proj = str((args or {}).get("project") or "").strip() or os.getcwd()
        try:
            _lim = max(1, min(50, int((args or {}).get("limit") or 12)))
        except Exception:
            _lim = 12
        _idx = _code_index_build(_proj, force=bool((args or {}).get("rebuild")))
        if not _idx.get("ok"):
            return _idx
        _ql = _q.lower()
        _res = []
        for _sy in _idx.get("symbols") or []:
            _nm = str(_sy.get("name") or "")
            _nl = _nm.lower()
            if _ql == _nl:
                _sc = 100
            elif _nl.startswith(_ql):
                _sc = 80
            elif _ql in _nl:
                _sc = 60
            else:
                continue
            _res.append({**_sy, "score": _sc})
        if len(_res) < _lim:
            for _f in _idx.get("files") or []:
                _p = str(_f.get("path") or "")
                if _ql in _p.lower():
                    _res.append({"name": os.path.basename(_p), "file": _p, "line": 1,
                                 "kind": "file", "score": 40})
        _res.sort(key=lambda x: (-int(x.get("score") or 0), str(x.get("file") or ""), int(x.get("line") or 0)))
        _out = _res[:_lim]
        return {"ok": True, "count": len(_out), "total_matches": len(_res),
                "root": _idx.get("root"), "counts": _idx.get("counts"),
                "results": _out}
    except Exception as e:
        return {"ok": False, "err": "code_search: %s" % str(e)[:200]}


