"""Extracted from gama_harness (gama_budget_precheck); live harness context resolved at call time."""


def budget_precheck(harness, messages, tools=None, model=None, sid=None, max_out=None):
    """Return None if within limits, or dict ready for response (budget_precheck=True).

    Computes prompt (messages + tool schemas) + max output; compares with remaining per-request and
    session budget. Does not change counters and does not call LLM.
    """
    h = harness
    _BUDGET_TLS = h._BUDGET_TLS
    _budget_est_out_tokens = h._budget_est_out_tokens
    _budget_est_tokens = h._budget_est_tokens
    _budget_limits = h._budget_limits
    _budget_rate = h._budget_rate
    _budget_state = h._budget_state
    _budget_status = h._budget_status
    _session_cost_24h = h._session_cost_24h
    _session_limit_usd = h._session_limit_usd
    _mu, _mt = _budget_limits()
    _lim = _session_limit_usd()
    if _mu <= 0 and _mt <= 0 and _lim <= 0:
        return None
    _prompt = 0
    try:
        for _m in (messages or []):
            _prompt += _budget_est_tokens(_m.get("content") if isinstance(_m, dict) else _m)
            try:
                if isinstance(_m, dict) and _m.get("tool_calls"):
                    _prompt += _budget_est_tokens(_m.get("tool_calls"))
            except Exception:
                pass
    except Exception:
        _prompt = 1
    if tools:
        _prompt += _budget_est_tokens(tools)
    try:
        _out = int(max_out or _budget_est_out_tokens(model))
    except Exception:
        _out = 4096
    _in_rate, _out_rate = _budget_rate(model)
    _est = (_prompt / 1e6) * _in_rate + (_out / 1e6) * _out_rate
    _sp, _tk, _cl = _budget_state()
    _sess = 0.0
    if _lim > 0 and sid:
        try:
            _sess = float(_session_cost_24h(sid))
        except Exception:
            _sess = 0.0
    _est_rec = {"prompt_tokens_est": int(_prompt), "output_tokens_est": int(_out),
                "estimate_usd": round(_est, 8), "spent_usd": round(_sp, 8),
                "tokens": int(_tk), "session_cost_usd": round(_sess, 8),
                "max_cost_usd": _mu, "max_tokens": _mt, "session_max_cost_usd": _lim,
                "model": str(model or ""), "llm_calls": int(_cl)}
    try:
        _BUDGET_TLS.precheck = _est_rec
    except Exception:
        pass
    _over = None
    _why = ""
    if _mu > 0 and (_sp + _est) > _mu:
        _over, _why = "cost", "procjena %.6f USD + potroseno %.6f > limit %.6f" % (_est, _sp, _mu)
    elif _mt > 0 and (_tk + _prompt + _out) > _mt:
        _over, _why = "tokens", "procjena %d + %d tokena > limit %d" % (_prompt, _out, _mt)
    elif _lim > 0 and (_sess + _sp + _est) > _lim:
        _over, _why = "session", "sesija %.6f + procjena %.6f > limit %.6f (24h)" % (_sess, _est, _lim)
    if not _over:
        return None
    return {"ok": False, "err": "budget_precheck", "budget_precheck": True, "budget": _over,
            "say": "Interrupted BEFORE LLM call: %s. Nothing was spent." % _why,
            "budget_status": _budget_status(sid, {"precheck": _est_rec}),
            "prompt_tokens_est": int(_prompt), "output_tokens_est": int(_out),
            "estimate_usd": round(_est, 8), "spent_usd": round(_sp, 8),
            "limit_usd": _mu, "limit_tokens": _mt, "session_limit_usd": _lim,
            "session_cost_usd": round(_sess, 8)}


