"""Extracted from gama_harness (_stop_gen_bump) into gama_core.runtime.stop_gen_bump; live harness context resolved at call time."""


def _stop_gen_bump(harness, sid):
    """STOP_GEN_V1: nova generacija za sid -> prekidaju se STARIJI runovi, novi ne."""
    h = harness
    _STOP_GEN = h._STOP_GEN
    _STOP_GEN_LOCK = h._STOP_GEN_LOCK
    _s = str(sid or "").strip()
    if not _s:
        return 0
    with _STOP_GEN_LOCK:
        _STOP_GEN[_s] = int(_STOP_GEN.get(_s) or 0) + 1
        if len(_STOP_GEN) > 5000:
            _STOP_GEN.clear()
        return _STOP_GEN[_s]

