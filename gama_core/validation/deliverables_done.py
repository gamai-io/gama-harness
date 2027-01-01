"""Extracted from gama_harness (gama_deliverables_done); live harness context resolved at call time."""


def deliverables_done(harness, text, cwd, traj):
    """GREEN_EARLY_DONE_V1: all file types mentioned by the task exist (after a green test).

    Prevents 6 extra steps after already finished work (calc.py + pytest green, while the model
    continues fs_read/test_run/ls/py). If the task also mentions .md and it is missing -> not done.
    """
    h = harness
    _DELIV_EXT_RE = h._DELIV_EXT_RE
    os = h.os
    try:
        _exts = {m.group(1).lower() for m in _DELIV_EXT_RE.finditer(str(text or ""))}
        if not _exts:
            return False
        def _deliv_ok_file(_fp):
            try:
                if not _fp or not os.path.isfile(_fp):
                    return False
                _sz = os.path.getsize(_fp)
                if str(_fp).lower().endswith(".md"):
                    return _sz >= 200
                return _sz > 0
            except Exception:
                return False
        _have = set()
        for _t in (traj or []):
            if (isinstance(_t, dict) and _t.get("ok")
                    and str(_t.get("tool")) in ("fs_write", "fs_edit", "file_put", "write_file",
                                                "multi_file_edit", "apply_patch")):
                _p = str((_t.get("args") or {}).get("path") or "")
                if _p and _deliv_ok_file(_p):
                    _have.add(os.path.splitext(_p)[1].lower().lstrip("."))
        if not cwd:
            try:
                _dirs = {os.path.dirname(str((_t.get("args") or {}).get("path") or ""))
                         for _t in (traj or [])
                         if isinstance(_t, dict) and _t.get("ok")
                         and str(_t.get("tool")) in ("fs_write", "fs_edit", "multi_file_edit")}
                _dirs = {d for d in _dirs if d and os.path.isdir(d)}
                if len(_dirs) == 1:
                    cwd = _dirs.pop()
            except Exception:
                pass
        if cwd and os.path.isdir(cwd):
            try:
                for _n in os.listdir(cwd):
                    if _n.startswith("."):
                        continue
                    _e = os.path.splitext(_n)[1].lower().lstrip(".")
                    if _e and _deliv_ok_file(os.path.join(cwd, _n)):  # DELIV_NONTRIVIAL_V1: stub REPORT.md (85B) nije done
                        _have.add(_e)
            except Exception:
                pass
        return _exts.issubset(_have)
    except Exception:
        return False


