"""Extracted from gama_harness (_repo_files_search) into gama_core.tools.repo_files_search; live harness context resolved at call time."""


def _repo_files_search(harness, root, q="", limit=50):
    """GET /repo/files: fuzzy file search across the ENTIRE repo root (cap 50)."""
    h = harness
    _REPO_FILES_CAP = h._REPO_FILES_CAP
    _re = h._re
    _repo_files_list = h._repo_files_list
    _repo_files_score = h._repo_files_score
    os = h.os
    _root = str(root or "").strip()
    if not _root or not os.path.isdir(_root):
        return {"ok": False, "err": "no repo root", "root": "", "files": []}
    _q = str(q or "").strip().lower().lstrip("@")
    try:
        _lim = int(limit or _REPO_FILES_CAP)
    except Exception:
        _lim = _REPO_FILES_CAP
    _lim = max(1, min(_lim, _REPO_FILES_CAP))
    _rp = os.path.realpath(_root)
    _paths = _repo_files_list(_root)
    if not _q:
        return {"ok": True, "root": _rp, "q": "", "count": len(_paths), "scanned": len(_paths),
                "files": [{"path": _p[0], "score": 0} for _p in _paths[:_lim]]}
    _qset = frozenset(_q)
    _rx = _re.compile(r"[^a-z0-9]+")
    _qflat = _rx.sub("", _q)
    _res = {"ok": True, "root": _rp, "q": _q, "count": 0, "scanned": len(_paths), "files": []}
    # KANDIDAT_V1: letters (from cache) + name (no fold) + smooth path (for "uiappjs" style).
    _scored = []
    for _rel, _ls in _paths:
        if not (_ls.issuperset(_qset) or _q in _rel or _qflat in _rx.sub("", _rel.lower())):
            continue
        _s = _repo_files_score(_q, _rel, _ls)
        if _s is not None:
            _scored.append((_s, len(_rel), _rel))
    _scored.sort()
    del _scored[_REPO_FILES_CAP:]   # 50 is also the response cap
    _res["count"] = len(_scored)
    _res["files"] = [{"path": _p, "score": _s} for _s, _n, _p in _scored[:_lim]]
    return _res

