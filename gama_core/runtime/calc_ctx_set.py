"""Extracted from gama_harness (_calc_ctx_set) into gama_core.runtime.calc_ctx_set; live harness context resolved at call time."""


def _calc_ctx_set(harness, sid, base, rate=0.0):
    h = harness
    _CALC_CTX = h._CALC_CTX
    time = h.time
    try:
        _sid = str(sid or "")
        if _sid:
            _CALC_CTX[_sid] = {"base": float(base), "rate": float(rate or 0), "ts": time.time()}
            if len(_CALC_CTX) > 500:
                for _k in list(_CALC_CTX)[:100]:
                    _CALC_CTX.pop(_k, None)
    except Exception:
        pass

