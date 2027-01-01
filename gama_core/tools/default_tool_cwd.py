"""Extracted from gama_harness (_default_tool_cwd) into gama_core.tools.default_tool_cwd; live harness context resolved at call time."""


def _default_tool_cwd(harness):
    h = harness
    _GAMA_REPOS_DIR = h._GAMA_REPOS_DIR
    _cwd_effective = h._cwd_effective
    _external_profile = h._external_profile
    os = h.os
    try:
        if not _external_profile():
            _d = os.path.join(_GAMA_REPOS_DIR, "workspace")
            if os.path.isdir(_d):
                return _d
        return _cwd_effective()
    except Exception:
        return _cwd_effective()

