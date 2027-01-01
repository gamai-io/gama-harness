"""Extracted from gama_harness (_ctx_pressure) into gama_core.sessions.ctx_pressure; live harness context resolved at call time."""


def _ctx_pressure(harness, sid=None, model=None):
    """CTX_PRESSURE_V1: actual pressure (history + system prompt + hard data) in tokens.

    Measured (ctx_audit): _hist_tokens alone underestimates by 2.04x because it does not see the system/tool layer.
    """
    h = harness
    CONFIG = h.CONFIG
    _context_window = h._context_window
    _hard_facts = h._hard_facts
    _hist_tokens = h._hist_tokens
    _sess_deque = h._sess_deque
    _sess_model_get = h._sess_model_get
    _sys_prompt = h._sys_prompt
    try:
        _hist = _hist_tokens(list(_sess_deque(sid)))
        _sys = 0
        try:
            _sys = (len(_sys_prompt()) + 3) // 4
        except Exception:
            _sys = 0
        _hf = 0
        try:
            _hf = (len(_hard_facts(sid)) + 3) // 4
        except Exception:
            _hf = 0
        _tot = _hist + _sys + _hf
        _win = _context_window(model or _sess_model_get(sid) or str(CONFIG.get("model") or ""))
        return {"tokens": _tot, "hist": _hist, "sys": _sys, "facts": _hf,
                "window": _win, "pct": (round(100.0 * _tot / _win, 1) if _win else 0.0)}
    except Exception:
        return {"tokens": 0, "hist": 0, "sys": 0, "facts": 0, "window": 0, "pct": 0.0}

