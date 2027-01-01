"""Extracted from gama_harness (_git_default_repo) into gama_core.tools.git_default_repo; live harness context resolved at call time."""


def _git_default_repo(harness):
    """T1-GIT (2026-10-21): default repo = the ACTUAL git repo (previously it was workspace/shared which is not git -> rc=128)."""
    h = harness
    _GAMAOS_DIR = h._GAMAOS_DIR
    _GAMA_REPOS_DIR = h._GAMA_REPOS_DIR
    _SID_LAST_DIR = h._SID_LAST_DIR
    _WT_TLS = h._WT_TLS
    _cur_sid_now = h._cur_sid_now
    os = h.os
    try:
        _wd = getattr(_WT_TLS, "dir", None)
        if _wd and os.path.exists(os.path.join(_wd, ".git")):
            return _wd
    except Exception:
        pass
    # local-model_DEFAULT_LAST_V1 (2026-12-08, proof: the agent was doing test_run/git while the default was
    _pref = ""
    try:
        _sd0 = _SID_LAST_DIR.get(str(_cur_sid_now() or "")) or ""
        if _sd0 and os.path.isdir(_sd0):
            _pref = _sd0
    except Exception:
        _pref = ""
    if not _pref:
        _pref = os.path.join(_GAMA_REPOS_DIR, "workspace")
    try:
        if os.path.exists(os.path.join(_pref, ".git")):
            return _pref
        if os.path.isdir(_GAMA_REPOS_DIR):
            for _root, _dirs, _files in os.walk(_GAMA_REPOS_DIR):
                if os.path.exists(os.path.join(_root, ".git")):
                    return _root
                _dirs[:] = [d for d in _dirs if d != ".git"][:30]
    except Exception:
        pass
    return _GAMAOS_DIR

