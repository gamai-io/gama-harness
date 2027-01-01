"""Extracted from gama_harness (_budget_status) into gama_core.runtime.budget_status; live harness context resolved at call time."""


def _budget_status(harness, sid=None, extra=None):
    """Current budget status (for response): limits, spent, last call estimate, session."""
    h = harness
    _BUDGET_TLS = h._BUDGET_TLS
    _budget_limits = h._budget_limits
    _budget_state = h._budget_state
    _session_cost_24h = h._session_cost_24h
    _session_limit_usd = h._session_limit_usd
    _mu, _mt = _budget_limits()
    _sp, _tk, _cl = _budget_state()
    _lim = _session_limit_usd()
    _sess = 0.0
    if sid:
        try:
            _sess = float(_session_cost_24h(sid))
        except Exception:
            _sess = 0.0
    _st = {"max_cost_usd": _mu, "max_tokens": _mt, "spent_usd": round(_sp, 8),
           "tokens": _tk, "llm_calls": _cl, "session_max_cost_usd": _lim,
           "session_cost_usd": round(_sess, 8)}
    try:
        _last = getattr(_BUDGET_TLS, "precheck", None)
        if isinstance(_last, dict):
            _st["last_estimate"] = _last
    except Exception:
        pass
    if isinstance(extra, dict):
        _st.update(extra)
    return _st

