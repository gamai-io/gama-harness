"""Extracted from gama_harness (_subagent_repo) into gama_core.sessions.subagent_repo; live harness context resolved at call time."""


def _subagent_repo(harness, repo_hint=None):
    """SUBAGENT_WORKTREE_V1: nadji git repo (explicit > efektivni cwd > default repo)."""
    h = harness
    _cwd_effective = h._cwd_effective
    _git_default_repo = h._git_default_repo
    _nt_run = h._nt_run
    os = h.os
    _c = []
    if repo_hint:
        _c.append(str(repo_hint))
    try:
        _c.append(_cwd_effective())
    except Exception:
        pass
    try:
        _c.append(_git_default_repo())
    except Exception:
        pass
    for _x in _c:
        _x = str(_x or "").strip()
        if not _x:
            continue
        _x = os.path.abspath(_x)
        if not os.path.isdir(_x):
            continue
        _r = _nt_run(["git", "-C", _x, "rev-parse", "--show-toplevel"], _x, 10)
        if _r.get("ok"):
            _top = str(_r.get("out") or "").strip().splitlines()
            if _top and os.path.isdir(_top[-1].strip()):
                return _top[-1].strip()
    return None

