"""Extracted from gama_harness (_nt3_code_effective_allow) into gama_core.tools.nt3_code_effective_allow; live harness context resolved at call time."""


def _nt3_code_effective_allow(harness):
    """Efektivna allowlista: OFF = tacno _NT3_CODE_ALLOW; ON = legacy + safe extra + env safe."""
    h = harness
    _NT3_CODE_ALLOW = h._NT3_CODE_ALLOW
    _NT3_CODE_BROAD_EXTRA = h._NT3_CODE_BROAD_EXTRA
    _nt3_code_broad_enabled = h._nt3_code_broad_enabled
    _nt3_code_known_tool_names = h._nt3_code_known_tool_names
    _nt3_code_name_denied = h._nt3_code_name_denied
    os = h.os
    if not _nt3_code_broad_enabled():
        return set(_NT3_CODE_ALLOW)
    _allow = set(_NT3_CODE_ALLOW) | set(_NT3_CODE_BROAD_EXTRA)
    _raw = str(os.environ.get("GAMA_CODE_MODE_TOOLS", "") or "")
    if _raw.strip():
        _known = _nt3_code_known_tool_names()
        for _part in _raw.split(","):
            _n = str(_part or "").strip()
            if not _n or _n in _allow or _nt3_code_name_denied(_n):
                continue
            if _n in _known:
                _allow.add(_n)
    return _allow

