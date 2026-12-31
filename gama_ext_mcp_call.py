"""Extracted from gama_harness (gama_ext_mcp_call); live harness context resolved at call time."""


def ext_mcp_call(harness, name, args):
    """EXT_MCP_CALL_V1: call external MCP tool via stdio manager.

    PERF-01: rebuild is allowed ONLY when the manager is truly empty AFTER waiting
    (background start may still be running). Before every swap the old fleet is SHUT DOWN
    (_mcp_reset -> MCPManager.stop), so there are no duplicate processes.
    """
    h = harness
    _MCPM_SENTINEL = h._MCPM_SENTINEL
    _mcp_is_mgr = h._mcp_is_mgr
    _mcp_mgr = h._mcp_mgr
    _mcp_reset = h._mcp_reset
    _profile_gate_blocked = h._profile_gate_blocked
    os = h.os
    time = h.time
    _pgm1 = _profile_gate_blocked(name, args if isinstance(args, dict) else {})
    if _pgm1:
        return _pgm1
    try:
        _mm = _mcp_mgr()
        if _mcp_is_mgr(_mm) and not getattr(_mm, "servers", None):   # EXTMCP_EMPTY_REBUILD_V1
            # sacekaj da background start napuni servers (ne resetuj odmah -> dupli fleet)
            _w = time.time() + float(os.environ.get("GAMA_MCP_EMPTY_WAIT", "20") or 20)
            while time.time() < _w and not getattr(_mm, "servers", None):
                if getattr(_mm, "_stopped", False):
                    break
                time.sleep(0.25)
            if not getattr(_mm, "servers", None):
                _mcp_reset("empty-rebuild")
                _mm = _mcp_mgr()
                if _mm:
                    _w = time.time() + 30
                    while time.time() < _w and not getattr(_mm, "servers", None):
                        time.sleep(0.5)
        if (not _mm) or (_mm is _MCPM_SENTINEL):
            return {"ok": False, "err": "External MCP manager is not ready"}
        _to = int(os.environ.get("GAMA_MCP_TIMEOUT", "300") or 180)
        _r = _mm.call(name, args or {}, timeout=_to)
        if isinstance(_r, dict) and "nepoznat MCP alat" in str(_r.get("err") or ""):  # EXT_MCP_REINIT_V1
            try:
                _mcp_reset("unknown-tool-reinit")
                _mm2 = _mcp_mgr()
                if _mm2:
                    _r = _mm2.call(name, args or {}, timeout=_to)
            except Exception:
                pass
        if isinstance(_r, dict):
            _r.setdefault("via", "ext_mcp")
            return _r
        return {"ok": True, "result": _r, "via": "ext_mcp"}
    except Exception as _e:
        return {"ok": False, "err": "ext MCP: %s" % str(_e)[:160]}


