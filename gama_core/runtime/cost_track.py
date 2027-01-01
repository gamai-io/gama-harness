"""Extracted from gama_harness (_cost_track) into gama_core.runtime.cost_track; live harness context resolved at call time."""


def _cost_track(harness, res, model=""):
    h = harness
    _BUDGET_FORCE_V = h._BUDGET_FORCE_V
    _COSTG = h._COSTG
    _CUR_SID_V = h._CUR_SID_V
    _bench_sid_has = h._bench_sid_has
    os = h.os
    time = h.time
    __file__ = h.__file__
    try:
        if _COSTG is None or not isinstance(res, dict):
            return
        try:  # COST_SKIP_BENCH_V1 (2026-11-30): mjerni pozivi ne trose korisnicki dnevni cap
            _cs = str(_CUR_SID_V.get() or "")
            _bf0 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_budget_force")
            _forced = os.path.isfile(_bf0) and (time.time() - os.path.getmtime(_bf0)) < 6 * 3600
            # BUDGET_TRUST_V2 (subagent audit): klijentski sid prefix vise NE preskace dnevni cap;
            if _forced or _BUDGET_FORCE_V.get() or (_cs and _bench_sid_has(_cs)):
                return
        except Exception:
            pass
        _u = res.get("usage") or {}
        if not _u:
            # COST_ESTIMATE_V1: neki putevi (reasoner/explain) ne vracaju usage -> procjena iz duzine
            _c = str((res.get("message") or {}).get("content") or "")
            if not _c:
                return
            _u = {"prompt_tokens": 0, "completion_tokens": max(1, len(_c) // 4), "estimated": True}
        _COSTG.track(str(_CUR_SID_V.get() or "default"), _u, model=str(model or res.get("model") or ""))
    except Exception:
        pass

