"""Extracted from gama_harness (_perm_target) into gama_core.security.perm_target; live harness context resolved at call time."""


def _perm_target(harness, tool, args):
    """Extract the text that is matched for the tool (command or path)."""
    h = harness
    _PERM_TOOL_FIELDS = h._PERM_TOOL_FIELDS
    try:
        _t = str(tool or "").lower()
        _fields = _PERM_TOOL_FIELDS.get(_t)
        if not _fields:
            return ""
        for _k in _fields:
            _v = (args or {}).get(_k)
            if isinstance(_v, str) and _v.strip():
                return _v
        return ""
    except Exception:
        return ""

