"""Extracted from gama_harness (_cost_blocked) into gama_core.llm.cost_blocked; live harness context resolved at call time."""


def _cost_blocked(harness):
    """Return None if ok, otherwise dict for response."""
    h = harness
    _COSTG = h._COSTG
    _CUR_SID_V = h._CUR_SID_V
    try:
        if _COSTG is None:
            return None
        _cb = _COSTG.check(str(_CUR_SID_V.get() or "default"))
        if _cb.get("ok"):
            return None
        return {"ok": False, "engine": "budget", "steps": 0,
                "say": "Interrupted: session budget exceeded (spent $%.4f, cap $%.4f)."
                       "Podigni GAMA_SID_CAP_USD ili otvori novu sesiju." % (
                           float(_cb.get("spent") or 0), float(_cb.get("cap") or 0)),
                "budget": _cb}
    except Exception:
        return None

