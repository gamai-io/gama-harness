# -*- coding: utf-8 -*-
"""P0-3b: deterministic OS sandbox status summary (stdlib only).

No top-level gama_harness import; harness argument is optional and unused
(kept for wrapper compatibility). Never raises on bad env.
"""
import os
import shutil

_TRUTHY = ("1", "true", "on", "yes")
_OFF_MODES = ("0", "false", "off", "no", "never")


def _env_truthy(name):
    try:
        return str(os.environ.get(name, "") or "").strip().lower() in _TRUTHY
    except Exception:
        return False


def _env_mode(name, default):
    try:
        _v = os.environ.get(name)
        if _v is None or not str(_v).strip():
            return default
        return str(_v).strip().lower()
    except Exception:
        return default


def _detect_engine():
    try:
        if shutil.which("bwrap"):
            return "bwrap"
        if shutil.which("srt"):
            return "srt"
    except Exception:
        pass
    return None


def sandbox_status(harness=None):
    """Return deterministic sandbox status dict."""
    engine = _detect_engine()
    required = _env_truthy("GAMA_REQUIRE_SANDBOX")
    exec_mode = _env_mode("GAMA_SANDBOX_EXEC", "auto")
    bypassed = _env_truthy("GAMA_SANDBOX_BYPASS")
    available = bool(engine)
    if bypassed or exec_mode in _OFF_MODES:
        status = "bypassed"
    elif available:
        status = "active"
    else:
        status = "unavailable"
    warning = ""
    if status == "unavailable":
        if required:
            warning = "sandbox required but no bwrap/srt available"
        else:
            warning = "no bwrap/srt available; sandbox disabled"
    return {
        "engine": engine,
        "available": available,
        "required": required,
        "exec_mode": exec_mode,
        "bypassed": bypassed,
        "scope": "non-owner" if exec_mode == "auto" else "all",
        "status": status,
        "warning": warning,
    }
