"""Extracted from gama_harness (_nt3_code_token_new) into gama_core.tools.nt3_code_token_new; live harness context resolved at call time."""


def _nt3_code_token_new(harness, tools=None, sid=""):
    """NATIVE_TOOLS_3_V1: ephemeral token (TTL 600s) only for /mcp/call allowlist from loopback."""
    h = harness
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _NT3_CODE_TOKENS = h._NT3_CODE_TOKENS
    _NT3_CODE_TOK_LOCK = h._NT3_CODE_TOK_LOCK
    _nt3_code_effective_allow = h._nt3_code_effective_allow
    time = h.time
    import secrets as _sec
    _tok = "gct_" + _sec.token_urlsafe(24)
    _allow = _nt3_code_effective_allow()
    if tools:
        _want = set(str(x).strip() for x in tools if str(x).strip())
        _allow = _allow & _want if _want else set()
    try:
        from gama_core.agent.code_mode_callbacks import enabled_callback_names as _ecb
        _cb_names = sorted(set(_ecb(h)) & {"llm"})
    except Exception:
        _cb_names = []
    try:
        import os as _os
        _cb_max = max(0, min(50, int(_os.environ.get("GAMA_CODE_MODE_SCRIPT_CB_MAX", "8") or 8)))
    except Exception:
        _cb_max = 8
    if _cb_max < 0:
        _cb_max = 0
    _now = time.time()
    with _NT3_CODE_TOK_LOCK:
        for _k in [k for k, v in _NT3_CODE_TOKENS.items() if float(v.get("exp") or 0) < _now]:
            _NT3_CODE_TOKENS.pop(_k, None)
        try:
            _owner_tok = str(_CUR_TOKEN_V.get() or "")
        except Exception:
            _owner_tok = ""
        _NT3_CODE_TOKENS[_tok] = {"exp": _now + 600, "tools": _allow, "sid": str(sid or "")[:120],
                                  "owner_tok": _owner_tok, "used": 0,
                                  "callbacks": _cb_names, "cb_used": 0, "cb_max": _cb_max}
    return _tok, _allow

