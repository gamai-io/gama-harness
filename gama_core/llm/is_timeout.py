"""Extracted from gama_harness (_is_timeout) into gama_core.llm.is_timeout; live harness context resolved at call time."""


def _is_timeout(harness, exc):
    """PROV_TIMEOUT_V1: recognize timeout regardless of library."""
    h = harness
    requests = h.requests
    socket = h.socket
    try:
        if isinstance(exc, (TimeoutError, socket.timeout)):
            return True
        _ex = getattr(requests, "exceptions", None)
        _to = getattr(_ex, "Timeout", None) if _ex is not None else None
        if _to is not None and isinstance(exc, _to):
            return True
        return "timeout" in type(exc).__name__.lower()
    except Exception:
        return False

