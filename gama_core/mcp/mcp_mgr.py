"""Extracted from gama_harness (_mcp_mgr) into gama_core.mcp.mcp_mgr; live harness context resolved at call time."""


def _mcp_mgr(harness):
    h = harness
    WORKDIR = h.WORKDIR
    _MCPM = h._MCPM
    _MCPM_LOCK = h._MCPM_LOCK
    _MCPM_SENTINEL = h._MCPM_SENTINEL
    _MCP_FLEETS = h._MCP_FLEETS
    _external_profile = h._external_profile
    _nt4_mcp_apply_disabled = h._nt4_mcp_apply_disabled
    json = h.json
    log = h.log
    os = h.os
    threading = h.threading
    cur=_MCPM[0]
    if cur is not None and cur is not _MCPM_SENTINEL:
        return cur
    with _MCPM_LOCK:
        cur=_MCPM[0]
        if cur is not None and cur is not _MCPM_SENTINEL:
            return cur
        if cur is _MCPM_SENTINEL:
            return cur
        _MCPM[0]=_MCPM_SENTINEL
        _mgr=None
        try:
            import importlib.util as _ilu
            _sp=_ilu.spec_from_file_location("gama_mcp_stdio", os.path.join(WORKDIR,"gama_mcp_stdio.py"))
            _m=_ilu.module_from_spec(_sp); _sp.loader.exec_module(_m)
            _mgr=_m.MCPManager()
            _MCPM[0]=_mgr
            _MCP_FLEETS[0]=int(_MCP_FLEETS[0])+1
            if not _external_profile():
                log("MCP_FLEET_COUNTER_V1: fleet #%d" % _MCP_FLEETS[0])
        except Exception as e:
            log("mcp stdin manager greska: %s"%str(e)[:150],"error"); _MCPM[0]=False
            return _MCPM[0]
    def _bg():
        try:
            _mgr.start(blocking=True)
            try: _nt4_mcp_apply_disabled(_mgr)  # NATIVE_TOOLS_4_V1: disable preskace server
            except Exception: pass
            log("GAMACODE_ALL_MCP_V1: %s" % json.dumps(_mgr.status(), ensure_ascii=False))
        except Exception as e:
            log("mcp bg start greska: %s"%str(e)[:150],"error")
    try:
        if str(os.environ.get("GAMA_MCP_BLOCKING","0")).lower() in ("1","true","on","yes"):
            _bg()
        else:
            threading.Thread(target=_bg, daemon=True).start()
    except Exception:
        pass
    return _mgr

