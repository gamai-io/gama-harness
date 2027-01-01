"""Extracted from gama_harness (_nearest_git_root) into gama_core.tools.nearest_git_root; live harness context resolved at call time."""


def _nearest_git_root(harness, p):
    """REVIEW_REPO_AUTO_V1 (2026-11-28): the nearest parent that is a git repo."""
    h = harness
    os = h.os
    try:
        _d = os.path.abspath(str(p or ""))
        if not os.path.isdir(_d):
            _d = os.path.dirname(_d)
        for _ in range(12):
            if os.path.isdir(os.path.join(_d, ".git")):
                return _d
            _up = os.path.dirname(_d)
            if _up == _d:
                break
            _d = _up
    except Exception:
        pass
    return ""

