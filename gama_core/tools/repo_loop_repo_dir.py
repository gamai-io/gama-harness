"""Extracted from gama_harness (_repo_loop_repo_dir) into gama_core.tools.repo_loop_repo_dir; live harness context resolved at call time."""


def _repo_loop_repo_dir(harness, text, traj):
    """Return the repo directory (has .git) from the text or from the cwd of the last command, or ""."""
    h = harness
    os = h.os
    re = h.re
    try:
        _cands = []
        for _m in re.finditer(r"(/[\w./+-]{3,})", str(text or "")):
            _cands.append(_m.group(1).rstrip(".,);:"))
        for _t in reversed(list(traj or [])[-8:]):
            if isinstance(_t, dict):
                _a = _t.get("args") or {}
                for _k in ("cwd", "workdir", "path", "file"):
                    _v = str(_a.get(_k) or "")
                    if _v.startswith("/"):
                        _cands.append(os.path.dirname(_v) if _k in ("path", "file") else _v)
        _BAD_GIT_ROOTS = ("/", "/tmp", "/home", "/opt", "/usr", "/var", "/etc", "/root")
        for _p in _cands:
            _d = _p
            for _range_i in range(4):
                if os.path.isdir(os.path.join(_d, ".git")):
                    _da = os.path.abspath(_d)
                    if _da in _BAD_GIT_ROOTS:
                        break
                    try:
                        import subprocess as _sp_g
                        _rv_g = _sp_g.run(["git", "-C", _da, "rev-parse", "--show-toplevel"],
                                          capture_output=True, text=True, timeout=3)
                        _top_g = (_rv_g.stdout or "").strip()
                        if _rv_g.returncode == 0 and _top_g and os.path.abspath(_top_g) not in _BAD_GIT_ROOTS:
                            return _top_g
                    except Exception:
                        pass
                    break
                _nd = os.path.dirname(_d.rstrip("/"))
                if _nd == _d:
                    break
                _d = _nd
    except Exception:
        pass
    return ""

