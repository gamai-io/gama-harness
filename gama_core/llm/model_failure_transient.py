"""Extracted from gama_harness (_model_failure_transient) into gama_core.llm.model_failure_transient; live harness context resolved at call time."""


def _model_failure_transient(harness, res):
    """Timeout/403/429/5xx/veza = kandidat za fallback. 400/validacija/safety NIKAD."""
    h = harness
    _model_fail_reason = h._model_fail_reason
    _re = h._re
    if not isinstance(res, dict) or res.get("ok"):
        return False
    if res.get("free") or res.get("budget_precheck"):
        return False
    _err = _model_fail_reason(res)
    _el = _err.lower()
    _st = res.get("http_status")
    try:
        if _st is not None and int(_st) == 400:
            return False
    except Exception:
        pass
    if ("400" in _el or "validation" in _el or "invalid" in _el or "safety" in _el
            or "content policy" in _el or "unknown model" in _el or "bad request" in _el
            or "unauthorized" in _el or "401" in _el):
        return False
    try:
        if _st is not None:
            _code = int(_st)
            return _code in (403, 408, 409, 425, 429) or _code >= 500
    except Exception:
        pass
    if res.get("timeout") or res.get("dead"):
        return True
    return bool(_re.search(r"timeout|timed out|deadline|403|429|50[0-9]|connection|reset|unavailable|overload|preopterec", _el))

