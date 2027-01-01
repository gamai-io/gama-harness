"""Extracted from gama_harness (gama_files_search); live harness context resolved at call time."""


def files_search(harness, q="", limit=50):
    """GET /files/search: recursive file search in the workspace root (product) or WORKDIR."""
    h = harness
    WORKDIR = h.WORKDIR
    _FILES_RUNTIME_RE = h._FILES_RUNTIME_RE
    _FILES_SEARCH_BUDGET_S = h._FILES_SEARCH_BUDGET_S
    _FILES_SEARCH_IGNORE = h._FILES_SEARCH_IGNORE
    _FILES_SEARCH_MAX = h._FILES_SEARCH_MAX
    _FILES_SEARCH_SCAN_MAX = h._FILES_SEARCH_SCAN_MAX
    _files_workspace_root = h._files_workspace_root
    _product_desktop = h._product_desktop
    os = h.os
    time = h.time
    _q = str(q or "").strip().lower()
    _search_root = _files_workspace_root() if _product_desktop() else WORKDIR
    try:
        _lim = int(limit or 50)
    except Exception:
        _lim = 50
    _lim = max(1, min(_FILES_SEARCH_MAX, _lim))
    _deadline = time.monotonic() + _FILES_SEARCH_BUDGET_S
    _seen = 0
    _found = []
    _stack = [_search_root]
    _root = os.path.realpath(_search_root)
    while _stack and _seen < _FILES_SEARCH_SCAN_MAX and time.monotonic() < _deadline:
        _d = _stack.pop()
        try:
            _it = os.scandir(_d)
        except OSError:
            continue
        with _it:
            for _e in _it:
                if _seen >= _FILES_SEARCH_SCAN_MAX or time.monotonic() >= _deadline:
                    break
                try:
                    if _e.is_dir(follow_symlinks=False):
                        if _e.name in _FILES_SEARCH_IGNORE:
                            continue
                        _stack.append(_e.path)
                        continue
                    if not _e.is_file(follow_symlinks=False):
                        continue
                except OSError:
                    continue
                _seen += 1
                _name = _e.name
                _name_l = _name.lower()
                if _FILES_RUNTIME_RE.search(_e.name):
                    continue
                try:
                    _rel = os.path.relpath(_e.path, _search_root)
                except Exception:
                    continue
                _rel = _rel.replace(os.sep, "/")
                if _q and _q not in _name_l and _q not in _rel.lower():
                    continue
                if _q:
                    if _name_l == _q:
                        _score = 0
                    elif _name_l.startswith(_q):
                        _score = 1
                    elif _q in _name_l:
                        _score = 2
                    else:
                        _score = 3
                else:
                    _score = 0
                try:
                    _st = _e.stat(follow_symlinks=False)
                    _size, _mtime = int(_st.st_size), int(_st.st_mtime)
                except OSError:
                    _size, _mtime = 0, 0
                _found.append({"path": _rel, "size": _size, "mtime": _mtime,
                               "_score": _score, "_abs": os.path.realpath(_e.path)})
    _found = [f for f in _found if f.get("_abs", "").startswith(_root + os.sep)]
    if _q:
        _found.sort(key=lambda f: (f.get("_score", 3), -f.get("mtime", 0), f.get("path", "")))
    else:
        _found.sort(key=lambda f: (-f.get("mtime", 0), f.get("path", "")))
    _out = []
    for _f in _found[:_lim]:
        _out.append({"path": _f["path"], "size": _f["size"], "mtime": _f["mtime"]})
    return {"ok": True, "q": _q, "count": len(_found), "returned": len(_out),
            "scanned": _seen, "files": _out}


