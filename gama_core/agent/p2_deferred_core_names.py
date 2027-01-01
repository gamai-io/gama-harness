"""Extracted from gama_harness (_p2_deferred_core_names) into gama_core.agent.p2_deferred_core_names; live harness context resolved at call time."""


def _p2_deferred_core_names(harness):
    """Core names from GAMA_P2_DEFERRED_CORE (comma list) or default."""
    h = harness
    _P2_DEFERRED_CORE = h._P2_DEFERRED_CORE
    os = h.os
    _raw = str(os.environ.get("GAMA_P2_DEFERRED_CORE", "") or "").strip()
    if not _raw:
        return list(_P2_DEFERRED_CORE)
    _out = []
    for _x in _raw.split(","):
        _n = str(_x or "").strip()
        if _n and _n not in _out:
            _out.append(_n)
    return _out or list(_P2_DEFERRED_CORE)

