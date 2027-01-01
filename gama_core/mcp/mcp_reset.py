"""Extracted from gama_harness (_mcp_reset) into gama_core.mcp.mcp_reset; live harness context resolved at call time."""


def _mcp_reset(harness, reason=""):
    """MCP_RESET_V1: before replacing the manager, MUST shut down the old fleet (terminate->wait3->kill).

    Without this, every rebuild leaves 18 live child processes (~1.5 GB) -> duplicate MCP set.
    Returns the old manager (or None). Idempotent.
    """
    h = harness
    _MCPM = h._MCPM
    _MCPM_LOCK = h._MCPM_LOCK
    _mcp_is_mgr = h._mcp_is_mgr
    log = h.log
    _old=None
    with _MCPM_LOCK:
        _old=_MCPM[0]
        _MCPM[0]=None
    if _mcp_is_mgr(_old):
        try:
            _n=_old.stop()
            log("MCP_RESET_V1 (%s): zaustavljeno %d procesa" % (reason or "?", int(_n or 0)))
        except Exception as _e:
            log("MCP_RESET_V1 stop greska: %s" % str(_e)[:150], "error")
    return _old

