"""Extracted from gama_harness (_has_dsml) into gama_core.text.has_dsml; live harness context resolved at call time."""


def _has_dsml(harness, s):
    h = harness
    _re = h._re
    try:
        _raw = str(s or "")
        t = _raw.upper()
    except Exception:
        return False
    if (("DSML" in t) and ("INVOKE" in t)):
        return True
    if "<TOOL_USE>" in t or "<TOOL_CALL>" in t:
        return True
    # W4_TOOLTAG_V1: literal file-tool tags are a leak just like tool_use -> retry in agent loop
    if _re.search(r'<\s*(?:fs_write|fs_edit|write_file|edit_file|multi_file_edit)\b', _raw, _re.I):
        return True
    if _re.search(r'"name"\s*:\s*"[a-z_]{3,}"\s*,\s*"arguments"', _raw, _re.I):
        return True
    return False

