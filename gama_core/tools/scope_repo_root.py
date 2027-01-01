"""Extracted from gama_harness (_scope_repo_root) into gama_core.tools.scope_repo_root; live harness context resolved at call time."""


def _scope_repo_root(harness, sid=""):
    """Active repo root of the task (from sid for swebench, prompt, or cwd)."""
    h = harness
    _cwd_effective = h._cwd_effective
    _re = h._re
    _repo_from_text = h._repo_from_text
    _scope_text_for = h._scope_text_for
    os = h.os
    try:
        _s = str(sid or "")
        _is_swe = _s.startswith(("swe-", "swebench-"))
        if _s.startswith("swebench-"):
            _rest = _s[len("swebench-"):]
            _iid = _re.sub(r"-\d+$", "", _rest)
            for _base in ("/tmp/swebench/run", "/tmp/swebench2/run", "/tmp/swebench/work"):
                _cand = os.path.join(_base, _iid, "repo")
                if os.path.isdir(_cand):
                    return os.path.abspath(_cand)
                _cand2 = os.path.join(_base, _iid)
                if os.path.isdir(_cand2) and os.path.isdir(os.path.join(_cand2, ".git")):
                    return os.path.abspath(_cand2)
        _t = str(_scope_text_for(sid) or "")
        _r = ""
        try:
            _r = _repo_from_text(_t) or ""
        except Exception:
            _r = ""
        if not _r:
            if _is_swe:
                return ""
            try:
                _r = _cwd_effective() or ""
            except Exception:
                _r = ""
        if _r and os.path.isdir(_r):
            return os.path.abspath(_r)
    except Exception:
        pass
    return ""

