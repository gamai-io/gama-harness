"""Extracted from gama_harness (_nt3_code_token_info) into gama_core.tools.nt3_code_token_info; live harness context resolved at call time."""


def _nt3_code_token_info(harness, tok):
    """NATIVE_TOOLS_3_V1: validan token -> info dict (used++), inace None."""
    h = harness
    _NT3_CODE_TOKENS = h._NT3_CODE_TOKENS
    _NT3_CODE_TOK_LOCK = h._NT3_CODE_TOK_LOCK
    time = h.time
    _t = str(tok or "").strip()
    if not _t:
        return None
    _now = time.time()
    with _NT3_CODE_TOK_LOCK:
        _i = _NT3_CODE_TOKENS.get(_t)
        if not isinstance(_i, dict) or float(_i.get("exp") or 0) < _now:
            _NT3_CODE_TOKENS.pop(_t, None)
            return None
        _i["used"] = int(_i.get("used") or 0) + 1
        return dict(_i)

