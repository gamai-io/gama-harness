"""Extracted from gama_harness (_ext_names) into gama_core.tools.ext_names; live harness context resolved at call time."""


def _ext_names(harness):
    """EXT_NAMES_V1: names of all external MCP tools (from cache/defs), TTL 300s."""
    h = harness
    _EXT_NAMES_C = h._EXT_NAMES_C
    _external_defs = h._external_defs
    time = h.time
    if time.time() - _EXT_NAMES_C["ts"] < 300 and _EXT_NAMES_C["set"]:
        return _EXT_NAMES_C["set"]
    _st = set()
    try:
        for _d in (_external_defs() or []):
            _fn = (_d.get("function") or {}).get("name")
            if _fn:
                _st.add(_fn)
    except Exception:
        pass
    if _st:
        _EXT_NAMES_C["set"] = _st
        _EXT_NAMES_C["ts"] = time.time()
    return _st

