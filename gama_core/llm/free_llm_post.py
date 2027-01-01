"""Extracted from gama_harness (_free_llm_post) into gama_core.llm.free_llm_post; live harness context resolved at call time."""


def _free_llm_post(harness, url, body, headers, timeout):
    """Free call with 2 retries (0.8s, 2s) on 429/503/engine_error."""
    h = harness
    _FREE_RATE_ERR = h._FREE_RATE_ERR
    _FREE_RETRY_DELAYS = h._FREE_RETRY_DELAYS
    _free_err_code = h._free_err_code
    _llm_post = h._llm_post
    _retry_after_s = h._retry_after_s
    log = h.log
    os = h.os
    time = h.time
    _last_code = 0
    _last_ra = None
    for _delay in _FREE_RETRY_DELAYS + (None,):
        _r = _llm_post(url, body, headers, timeout)
        _code = int(getattr(_r, "status_code", 0) or 0)
        _last_code = _code
        _ra = _retry_after_s(_r, None)
        if _ra is not None:
            _last_ra = _ra
        _retryable = _code in (429, 503) or _code >= 500
        _jj = {}
        if not _retryable:
            try:
                _jj = _r.json() or {}
            except Exception:
                _jj = {}
            if _free_err_code(_jj):
                _retryable = True
        if not _retryable:
            return {"resp": _r, "json": _jj}
        if _delay is None:
            break
        _d_free = float(_delay)
        try:
            _cap_f = float(os.environ.get("GAMA_FREE_RETRY_MAX_SLEEP", "5") or 5)
        except Exception:
            _cap_f = 5.0
        if _ra is not None:
            if float(_ra) > _cap_f:
                break
            _d_free = max(_d_free, float(_ra))
        try:
            log("FREE_RETRY_V1: %s HTTP %s -> retry %.1fs" % (str(url)[:70], _code or "err", _d_free))
        except Exception:
            pass
        time.sleep(_d_free)
    return {"err": _FREE_RATE_ERR, "rate_limited": True, "free": True,
            "retry_after": int(_last_ra or 60), "code": _last_code}

