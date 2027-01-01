"""Extracted from gama_harness (_nt_cell_val) into gama_core.tools.nt_cell_val; live harness context resolved at call time."""


def _nt_cell_val(harness, v):
    """NATIVE_TOOLS_2_V1: convert numeric strings to number (Excel), leave rest as text."""
    h = harness
    _re = h._re
    if isinstance(v, (int, float, bool)) or v is None:
        return v
    _s = str(v).strip()
    if not _s:
        return ""
    _c = _s.replace(" ", "")
    if _re.match(r"^-?[0-9]{1,3}(\.[0-9]{3})+(,[0-9]+)?$", _c):
        _c = _c.replace(".", "").replace(",", ".")
    elif _re.match(r"^-?[0-9]+,[0-9]+$", _c):
        _c = _c.replace(",", ".")
    try:
        if _re.match(r"^-?[0-9]+$", _c):
            return int(_c)
        if _re.match(r"^-?[0-9]*\.[0-9]+$", _c):
            return float(_c)
    except Exception:
        pass
    return _s

