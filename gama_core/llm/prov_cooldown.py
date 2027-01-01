"""Extracted from gama_harness (_prov_cooldown) into gama_core.llm.prov_cooldown; live harness context resolved at call time."""


def _prov_cooldown(harness, _dk, resp=None, exc=None, base=120):
    """DEAD_PROV_MARK_V2: 402, 401/403/404 -> 600s; 429/5xx -> Retry-After (cap 120) or base; timeout -> base."""
    h = harness
    DEAD_UNTIL = h.DEAD_UNTIL
    _PAY_NEED = h._PAY_NEED
    _is_timeout = h._is_timeout
    _retry_after_s = h._retry_after_s
    time = h.time
    try:
        _code = getattr(resp, "status_code", None)
        if _code is None and exc is not None:
            _code = getattr(getattr(exc, "response", None), "status_code", None)
        _code = int(_code or 0)
        if _code == 402:
            _PAY_NEED["ts"] = time.time()
        _r = resp if resp is not None else getattr(exc, "response", None)
        if _code in (402, 401, 403, 404):
            DEAD_UNTIL[_dk] = time.time() + 600
        elif _code == 429 or _code >= 500:
            _ra_c = _retry_after_s(_r, None)
            _wait_c = float(base) if _ra_c is None else float(_ra_c)
            DEAD_UNTIL[_dk] = time.time() + max(0.0, _wait_c)
        elif exc is not None and _is_timeout(exc):
            DEAD_UNTIL[_dk] = time.time() + base
        return DEAD_UNTIL.get(_dk)
    except Exception:
        return None

