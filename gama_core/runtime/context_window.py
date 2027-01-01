"""Extracted from gama_harness (_context_window) into gama_core.runtime.context_window; live harness context resolved at call time."""


def _context_window(harness, model=None):
    """CONTEXT_LIMITS lookup (substring, largest match); default 32k as opencode fallback."""
    h = harness
    CONTEXT_LIMITS = h.CONTEXT_LIMITS
    _CONTEXT_DEFAULT = h._CONTEXT_DEFAULT
    os = h.os
    _m = str(model or "").lower()
    try:  # DEEPINFRA_CTX_V1: model has its own window from env, not the 64k deepseek default
        _e = int(os.environ.get("GAMA_CONTEXT_DEFAULT") or 0)
    except Exception:
        _e = 0
    if _e and "deepinfra/" in _m:
        return _e
    _best = 0
    for _key, _win in CONTEXT_LIMITS.items():
        if _key in _m and int(_win) > _best:
            _best = int(_win)
    if _best:
        return _best
    try:
        _env = int(os.environ.get("GAMA_CONTEXT_DEFAULT") or 0)
    except Exception:
        _env = 0
    return max(2000, _env or _CONTEXT_DEFAULT)

