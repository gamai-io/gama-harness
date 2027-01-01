"""Extracted from gama_harness (_fleet_warm) into gama_core.integrations.fleet_warm; live harness context resolved at call time."""


def _fleet_warm(harness):
    """FLEET_GRID_WARM_V1: prvi /fleet/grid inace ~27s -> napuni kes u pozadini."""
    h = harness
    _fleet_grid_data = h._fleet_grid_data
    log = h.log
    time = h.time
    try:
        _t = time.time()
        _g = _fleet_grid_data()
        try:
            log("FLEET_GRID_WARM_V1: %.1fs online=%s/%s" % (
                time.time() - _t, (_g or {}).get("online"), (_g or {}).get("total")))
        except Exception:
            pass
        return _g
    except Exception as _e:
        try:
            log("FLEET_GRID_WARM_V1 greska: %s" % str(_e)[:140], "error")
        except Exception:
            pass
        return None

