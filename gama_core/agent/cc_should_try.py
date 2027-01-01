"""Extracted from gama_harness (_cc_should_try) into gama_core.agent.cc_should_try; live harness context resolved at call time."""


def _cc_should_try(harness, sid):
    h = harness
    _CC_BREAK = h._CC_BREAK
    _CC_STATE = h._CC_STATE
    time = h.time
    try:
        _s = str(sid or "x")
        _now = time.time()
        _st = _CC_STATE.get(_s) or {}
        if _st.get("tried"):
            return False
        if _now < float(_CC_BREAK.get("until") or 0):
            return False
        # ocisti stare zapise
        if len(_CC_STATE) > 400:
            for _k in [k for k, v in _CC_STATE.items() if _now - float(v.get("ts") or 0) > 3600][:200]:
                _CC_STATE.pop(_k, None)
        _CC_STATE[_s] = {"tried": True, "ts": _now}
        return True
    except Exception:
        return False

