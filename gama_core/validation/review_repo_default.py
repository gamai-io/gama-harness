"""Extracted from gama_harness (_review_repo_default) into gama_core.validation.review_repo_default; live harness context resolved at call time."""


def _review_repo_default(harness):
    """Order: folder of last write -> path from user text -> cwd -> WORKDIR."""
    h = harness
    WORKDIR = h.WORKDIR
    _cur_user = h._cur_user
    _cwd_effective = h._cwd_effective
    _nearest_git_root = h._nearest_git_root
    _re = h._re
    _sid_last_dir_get = h._sid_last_dir_get
    try:
        _r = _nearest_git_root(_sid_last_dir_get() or "")
        if _r:
            return _r
    except Exception:
        pass
    try:
        _t = str(_cur_user() or "")
        for _p in _re.findall(r"(/[^\s`'\"),;:]+)", _t)[:6]:
            _r = _nearest_git_root(_p.rstrip(".,;:"))
            if _r:
                return _r
    except Exception:
        pass
    try:
        _r = _nearest_git_root(_cwd_effective())
        if _r:
            return _r
    except Exception:
        pass
    return WORKDIR

