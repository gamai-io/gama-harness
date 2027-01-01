"""Extracted from gama_harness (_cwd_effective) into gama_core.tools.cwd_effective; live harness context resolved at call time."""


def _cwd_effective(harness):
    h = harness
    WORKDIR = h.WORKDIR
    _WT_TLS = h._WT_TLS
    _external_profile = h._external_profile
    os = h.os
    try:
        _d = getattr(_WT_TLS, "dir", None)
        if _d and os.path.isdir(_d):
            return _d
    except Exception:
        pass
    if _external_profile():
        for _env in ("GAMA_PROJECT_DIR", "GAMA_WORKDIR"):
            try:
                _d = str(os.environ.get(_env) or "").strip()
                if _d and os.path.isdir(_d):
                    return os.path.realpath(_d)
            except Exception:
                pass
        try:
            _cwd = os.getcwd()
            if _cwd and os.path.isdir(_cwd):
                return os.path.realpath(_cwd)
        except Exception:
            pass
    return WORKDIR

