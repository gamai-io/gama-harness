"""Extracted from gama_harness (_perm_project) into gama_core.security.perm_project; live harness context resolved at call time."""


def _perm_project(harness):
    """Project = absolute workdir of the session (or WORKDIR). Never returns anything outside FS roots."""
    h = harness
    WORKDIR = h.WORKDIR
    os = h.os
    try:
        _p = str(WORKDIR)
        try:
            from gama_dsc.tool_gate import _cwd_for as _cw
            _p = str(_cw() or _p)
        except Exception:
            pass
        _p = os.path.realpath(_p)
        return _p if os.path.isdir(_p) else os.path.realpath(str(WORKDIR))
    except Exception:
        return os.path.realpath(str(WORKDIR))

