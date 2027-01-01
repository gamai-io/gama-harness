"""Extracted from gama_harness (_hk_active) into gama_core.hooks.hk_active; live harness context resolved at call time."""


def _hk_active(harness, event):
    """True if gama_hooks has at least one hook for event (bounded 5s refresh)."""
    h = harness
    _HK = h._HK
    _HK_LOCK = h._HK_LOCK
    _HK_REFRESH_TS = h._HK_REFRESH_TS
    time = h.time
    try:
        if _HK is None:
            return False
        if event in h._HK_EV:
            return True
        _now = time.time()
        if _now - float(_HK_REFRESH_TS[0] or 0.0) > 5.0:
            _HK_REFRESH_TS[0] = _now
            try:
                _hs = _HK.load_hooks()
                _new_ev = {_ev for _ev, _xs in (_hs or {}).items() if _xs}
                with _HK_LOCK:
                    h._HK_EV = _new_ev
            except Exception:
                pass
        return event in h._HK_EV
    except Exception:
        return False
