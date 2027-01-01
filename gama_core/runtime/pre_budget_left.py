"""Extracted from gama_harness (_pre_budget_left) into gama_core.runtime.pre_budget_left; live harness context resolved at call time."""


def _pre_budget_left(harness, sid=""):
    h = harness
    _PRE_TLS = h._PRE_TLS
    _intent_get = h._intent_get
    os = h.os
    time = h.time
    try:
        _t0p = getattr(_PRE_TLS, "t0", None)
        if not _t0p:
            return 99.0
        _sk = str(sid or "")
        if _sk.startswith("swe-"):
            _d = 120.0
        else:
            _pl = _intent_get(_sk)
            _kd = str((_pl or {}).get("kind") or "")
            if _kd in ("question", "compare", "research", "code_read"):
                _d = float(os.environ.get("GAMA_PREAGENT_CHAT_S", "2") or 2)
            elif _kd in ("code_fix", "action"):
                _d = float(os.environ.get("GAMA_PREAGENT_CODE_S", "15") or 15)
            else:
                _d = float(os.environ.get("GAMA_PREAGENT_BUDGET_S", "15") or 15)
        return _d - (time.time() - float(_t0p))
    except Exception:
        return 99.0

