"""Extracted from gama_harness (_prov_backoff_delay) into gama_core.llm.prov_backoff_delay; live harness context resolved at call time."""


def _prov_backoff_delay(harness, resp, attempt=0):
    """Seconds to sleep before in-place retry: Retry-After (floor 1s, cap 5s) or capped exponential."""
    h = harness
    _retry_after_s = h._retry_after_s
    _ra = _retry_after_s(resp, None)
    if _ra is not None:
        if float(_ra) <= 0:
            return 1.0
        return min(5.0, float(_ra))
    try:
        return min(5.0, 0.5 * (2 ** max(0, int(attempt))))
    except Exception:
        return 0.5

