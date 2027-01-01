"""Extracted from gama_harness (_statusline_render) into gama_core.text.statusline_render; live harness context resolved at call time."""


def _statusline_render(harness, sid, tokens=None, elapsed_s=None, cost_usd=None):
    """If gama_statusline.py exists, return rendered statusline (otherwise "")."""
    h = harness
    CONFIG = h.CONFIG
    _context_window = h._context_window
    _external_profile = h._external_profile
    _hist_tokens = h._hist_tokens
    _sess_deque = h._sess_deque
    _sess_model_get = h._sess_model_get
    _slash_model_get = h._slash_model_get
    try:
        import gama_statusline as _SL
    except Exception:
        return ""
    try:
        _msgs = list(_sess_deque(sid))
        _model = _sess_model_get(sid) or _slash_model_get(sid) or str(CONFIG.get("model") or "")
        _ctxw = _context_window(_model)
        try:
            _toks = int(tokens or 0)
        except Exception:
            _toks = 0
        if _toks <= 0:
            _toks = _hist_tokens(_msgs)
        _state = {"model": _model, "sid": str(sid or ""), "messages": len(_msgs),
                  "tokens": _toks, "max_tokens": _ctxw, "context": _ctxw,
                  "elapsed_s": float(elapsed_s or 0),
                  "cost_usd": float(cost_usd or 0)}
        _o = _SL.render(_state, "concise")
        if isinstance(_o, str):
            if _external_profile():
                _o = " | ".join(_p for _p in _o.split(" | ") if not _p.startswith("fleet"))
            return _o
        if isinstance(_o, dict):
            return str(_o.get("text") or _o.get("statusline") or "")
    except Exception:
        pass
    return ""

