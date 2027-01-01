"""Extracted from gama_harness (gama_repo_files_walk); live harness context resolved at call time."""


def repo_files_walk(harness, root):
    """[(rel path, set of letters) ...] of text files under root; skips .git/node_modules/venv.

    Letters are computed once, during the walk (they're already in hand there), so the main score
    doesn't have to run `lower()` over 85k paths on every keystroke.
    """
    h = harness
    _REPO_FILES_IGNORE = h._REPO_FILES_IGNORE
    _REPO_FILES_SCAN_MAX = h._REPO_FILES_SCAN_MAX
    _REPO_FILES_SKIP_EXT = h._REPO_FILES_SKIP_EXT
    _REPO_FILES_TEXT_MAX = h._REPO_FILES_TEXT_MAX
    os = h.os
    _root = os.path.realpath(root)
    _rbase_len = len(_root.rstrip("/")) + 1
    _out = []
    _stack = [_root]
    _scanned = 0
    while _stack and _scanned < _REPO_FILES_SCAN_MAX:
        _d = _stack.pop()
        try:
            _it = os.scandir(_d)
        except OSError:
            continue
        with _it:
            for _e in _it:
                if _scanned >= _REPO_FILES_SCAN_MAX:
                    break
                try:
                    if _e.is_symlink():
                        continue
                    if _e.is_dir(follow_symlinks=False):
                        if _e.name in _REPO_FILES_IGNORE:
                            continue
                        _stack.append(_e.path)
                        continue
                    if not _e.is_file(follow_symlinks=False):
                        continue
                except OSError:
                    continue
                _scanned += 1
                _nm = _e.name
                if _nm.endswith((".pyc", ".pyo", ".min.js", ".map")):
                    continue
                _ext = os.path.splitext(_nm)[1].lower()
                if _ext in _REPO_FILES_SKIP_EXT:
                    continue
                try:
                    if _e.stat(follow_symlinks=False).st_size > _REPO_FILES_TEXT_MAX:
                        continue
                except OSError:
                    continue
                if _d == _root:
                    _rel = _nm
                else:
                    _rel = _d[_rbase_len:] + "/" + _nm
                _out.append((_rel, frozenset(_rel.lower())))
    _out.sort()
    return _out, _scanned


