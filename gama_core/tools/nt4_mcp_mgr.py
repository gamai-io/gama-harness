"""Extracted from gama_harness (_nt4_mcp_mgr) into gama_core.tools.nt4_mcp_mgr; live harness context resolved at call time."""


def _nt4_mcp_mgr(harness, wait_s=6.0):
    h = harness
    _MCPM_SENTINEL = h._MCPM_SENTINEL
    _mcp_mgr = h._mcp_mgr
    time = h.time
    _end = time.time() + max(0.0, float(wait_s))
    while True:
        _m = _mcp_mgr()
        if _m is not _MCPM_SENTINEL:
            return _m
        if time.time() >= _end:
            return _m
        time.sleep(0.25)

