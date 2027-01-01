"""Extracted from gama_harness (_daily_blocked) into gama_core.runtime.daily_blocked; live harness context resolved at call time."""


def _daily_blocked(harness):
    """Return dict for response if daily budget is exceeded, otherwise None."""
    h = harness
    _BUDGET_FORCE_V = h._BUDGET_FORCE_V
    _CUR_SID_V = h._CUR_SID_V
    _bench_sid_has = h._bench_sid_has
    _daily_budget_usd = h._daily_budget_usd
    _daily_spend = h._daily_spend
    os = h.os
    time = h.time
    __file__ = h.__file__
    try:
        if str(os.environ.get("GAMA_BUDGET_FORCE", "0")).lower() in ("1", "true", "on", "yes"):
            return None
        try:
            if _BUDGET_FORCE_V.get():   # BENCH_BUDGET_FORCE_V1: mjerni runovi svjesno prelaze dnevni cap
                return None
        except Exception:
            pass
        try:
            if _bench_sid_has(_CUR_SID_V.get() or ""):
                return None
        except Exception:
            pass
        try:
            _bf = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_budget_force")
            if os.path.isfile(_bf) and (time.time() - os.path.getmtime(_bf)) < 6 * 3600:
                return None
        except Exception:
            pass
        _cap = _daily_budget_usd()
        if _cap <= 0:
            return None
        _spent = _daily_spend()
        if _spent < _cap:
            return None
        return {"ok": False, "engine": "budget", "steps": 0,
                "say": ("Prekinuto: **dnevni budzet** je dostignut (potroseno $%.4f od $%.4f danas).\n\n"
                        "Opcije: (1) sacekaj do ponoci, (2) podigni limit `GAMA_DAILY_BUDGET`, "
                        "(3) jednokratno preskoci sa `GAMA_BUDGET_FORCE=1`.\n"
                        "Nista nije izvrseno." % (_spent, _cap)),
                "blocked": "daily_budget", "spent_usd": round(_spent, 6), "cap_usd": _cap}
    except Exception:
        return None

