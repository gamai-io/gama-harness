"""Extracted from gama_harness (gama_supervisor_summary); live harness context resolved at call time."""


def supervisor_summary(harness, text, out):
    """(issue<=800, changed_files+diff_stat, last_test_tail<=600) iz zadatka i trajektorije."""
    h = harness
    _gate_git_diff = h._gate_git_diff
    _repo_loop_state = h._repo_loop_state
    os = h.os
    _issue = " ".join(str(text or "").split())[:800]
    _tr = (out or {}).get("trajectory") or []
    _changed, _edited, _paths = [], [], []
    _mut = ("fs_write", "fs_edit", "multi_file_edit", "apply_patch", "file_put", "write_file")
    for _t in _tr:
        if not isinstance(_t, dict) or not _t.get("ok"):
            continue
        if str(_t.get("tool") or "") in _mut:
            _a = _t.get("args") or {}
            _p = str(_a.get("path") or _a.get("dst_path") or _a.get("dst") or "")
            if _p:
                _edited.append(os.path.basename(_p))
                if _p not in _paths:
                    _paths.append(_p)
    try:
        _diff = _gate_git_diff(_paths[:4]) if _paths else ""
    except Exception:
        _diff = ""
    if _diff.strip():
        _add = _rem = _nf = 0
        for _ln in _diff.splitlines():
            if _ln.startswith("+++") or _ln.startswith("---"):
                continue
            if _ln.startswith("+"):
                _add += 1
            elif _ln.startswith("-"):
                _rem += 1
            elif _ln.startswith("diff --git"):
                _nf += 1
        _changed = "fajlovi: %s | diff: +%d/-%d, %d hunk-fajl" % (
            ", ".join(_edited[:8]) or "-", _add, _rem, _nf)
    else:
        _changed = "fajlovi: %s | diff: (nema git diff-a)" % (", ".join(_edited[:8]) or "-")
    try:
        _i, _rc, _tail = _repo_loop_state(_tr)
    except Exception:
        _i, _rc, _tail = -1, None, ""
    _tlast = " ".join(str(_tail or "").split())[-600:] if _tail else "(nema test izlaza)"
    if _rc is not None:
        _tlast = "rc=%s " % _rc + _tlast
    return _issue, _changed, _tlast


