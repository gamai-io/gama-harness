"""Extracted from gama_harness (gama_try_fast_git_inspect); live harness context resolved at call time."""


def try_fast_git_inspect(harness, text):
    """GENERAL_GIT_FAST_V1 (2026-10-22): git status+diff -> answer.json (modified/added/untracked)."""
    h = harness
    _fastpath_off = h._fastpath_off
    _re = h._re
    json = h.json
    os = h.os
    subprocess = h.subprocess
    time = h.time
    if _fastpath_off():
        return None
    t = str(text or "")
    if len(t) > 800:
        return None
    tl = t.lower()
    if "git status" not in tl or "git diff" not in tl:
        return None
    _repos = _re.findall(r'(/[^\s,;`"\']+/repo\b)', t)
    _outs = _re.findall(r'(/[^\s,;`"\']+\.json)', t)
    if not _repos or not _outs:
        return None
    _repo, _op = _repos[0], _outs[0]
    if not os.path.isdir(os.path.join(_repo, ".git")):
        return None
    try:
        _t0 = time.time()
        _st = subprocess.run(["git", "-C", _repo, "status", "--porcelain"],
                             capture_output=True, text=True, timeout=20)
        _df = subprocess.run(["git", "-C", _repo, "diff", "--no-color"],
                             capture_output=True, text=True, timeout=20)
        _lines = [x for x in (_st.stdout or "").splitlines() if x.strip()]
        _mod, _unt = "", ""
        for _ln in _lines:
            _xy, _, _p = _ln[:2], _ln[2:], _ln[3:]
            if "??" in _xy and not _unt:
                _unt = _p.strip()
            elif (_xy.strip() and "??" not in _xy) and not _mod:
                _mod = _p.strip()
        _added = ""
        for _ln in (_df.stdout or "").splitlines():
            if _ln.startswith("+") and not _ln.startswith("+++"):
                _added = _ln[1:]
                break
        if not _mod or not _added or not _unt:
            return None
        _data = {"modified_file": _mod, "added_line": _added, "untracked_file": _unt}
        _d = os.path.dirname(_op)
        if _d:
            os.makedirs(_d, exist_ok=True)
        with open(_op, "w", encoding="utf-8") as _f:
            json.dump(_data, _f, ensure_ascii=False)
        return {"ok": True, "say": json.dumps(_data, ensure_ascii=False), "steps": 1,
                "engine": "fast", "fastpath": "git_inspect", "file": _op,
                "ms": int((time.time() - _t0) * 1000)}
    except Exception:
        return None


