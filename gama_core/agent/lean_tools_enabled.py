"""Extracted from gama_harness (_lean_tools_enabled) into gama_core.agent.lean_tools_enabled; live harness context resolved at call time."""


def _lean_tools_enabled(harness, model=None):
    """SMALL_MODEL_LEAN_V1: compact toolset for 9B/local models (Mujo gold06 etc.)."""
    h = harness
    _LEAN_DEFAULT_PATTERNS = h._LEAN_DEFAULT_PATTERNS
    os = h.os
    try:
        _raw = str(os.environ.get("GAMA_LEAN_TOOLS", "auto") or "auto").strip().lower()
        if _raw in ("1", "true", "on", "yes", "always"):
            return True
        if _raw in ("0", "false", "off", "no", "never"):
            return False
        _m = str(model or "").lower()
        if not _m:
            return False
        _pats = str(os.environ.get("GAMA_LEAN_MODEL_PATTERNS", _LEAN_DEFAULT_PATTERNS) or _LEAN_DEFAULT_PATTERNS)
        for _p in _pats.split(","):
            _p = _p.strip().lower()
            if _p and _p in _m:
                return True
    except Exception:
        pass
    return False

