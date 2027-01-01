"""Extracted from gama_harness (fleet_summary) into gama_core.integrations.fleet_summary; live harness context resolved at call time."""


def fleet_summary(harness):
    h = harness
    _FLEET_SUM_CACHE = h._FLEET_SUM_CACHE
    _FLEET_SWR = h._FLEET_SWR
    _fleet_mod = h._fleet_mod
    _threading = h._threading
    time = h.time
    now = time.time()
    try:
        if _FLEET_SUM_CACHE["s"]:
            _age = now - _FLEET_SUM_CACHE["t"]
            if _age < 30:  # FLEET_FRESH_30_V1: kratak kes, manje laznih "offline"
                return _FLEET_SUM_CACHE["s"]
            if _age < 180:
                if not _FLEET_SWR["busy"] and (now - _FLEET_SWR["t"]) > 30:
                    _FLEET_SWR["busy"] = 1; _FLEET_SWR["t"] = now
                    def _bg():
                        try:
                            _m = _fleet_mod()
                            _s = _m.summary_text() if _m else ""
                            if _s:
                                _FLEET_SUM_CACHE["t"] = time.time(); _FLEET_SUM_CACHE["s"] = _s
                        except Exception:
                            pass
                        finally:
                            _FLEET_SWR["busy"] = 0
                    _threading.Thread(target=_bg, daemon=True).start()
                return _FLEET_SUM_CACHE["s"]
    except Exception:
        pass
    m=_fleet_mod()
    s = m.summary_text() if m else ""
    try:
        if s:
            _FLEET_SUM_CACHE["t"] = time.time(); _FLEET_SUM_CACHE["s"] = s
    except Exception:
        pass
    return s

