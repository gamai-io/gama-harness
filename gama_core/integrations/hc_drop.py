"""Extracted from gama_harness (_hc_drop) into gama_core.integrations.hc_drop; live harness context resolved at call time."""


def _hc_drop(harness, host, port):
    h = harness
    _HC_POOL = h._HC_POOL
    try:
        s = _HC_POOL.pop((host, port), None)
        if s:
            s.close()
    except Exception:
        pass

