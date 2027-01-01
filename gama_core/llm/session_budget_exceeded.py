"""Extracted from gama_harness (_session_budget_exceeded) into gama_core.llm.session_budget_exceeded; live harness context resolved at call time."""


def _session_budget_exceeded(harness, sid):
    """None = u granicama; dict = prekoracen sesijski cap (spremno za odgovor)."""
    h = harness
    _session_cost_24h = h._session_cost_24h
    _session_limit_usd = h._session_limit_usd
    _lim = _session_limit_usd()
    if _lim <= 0:
        return None
    _c = _session_cost_24h(sid)
    if _c <= _lim:
        return None
    return {"ok": False, "err": "session_budget", "limit": _lim,
            "session_cost_usd": round(_c, 6), "window_h": 24, "sid": str(sid or "")[:80]}

