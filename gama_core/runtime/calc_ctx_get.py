"""Extracted from gama_harness (_calc_ctx_get) into gama_core.runtime.calc_ctx_get; live harness context resolved at call time."""


def _calc_ctx_get(harness, sid):
    h = harness
    _CALC_CTX = h._CALC_CTX
    time = h.time
    try:
        _v = _CALC_CTX.get(str(sid or ""))
        if _v and (time.time() - float(_v.get("ts") or 0)) < 7200:
            return _v
    except Exception:
        pass
    return None

