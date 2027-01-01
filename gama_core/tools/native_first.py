"""Extracted from gama_harness (_native_first) into gama_core.tools.native_first; live harness context resolved at call time."""


def _native_first(harness, name, args):
    h = harness
    _NATIVE_FIRST = h._NATIVE_FIRST
    try:
        if str((args or {}).get("via") or "").strip().lower() == "mcp":
            return False
    except Exception:
        pass
    return str(name) in _NATIVE_FIRST

