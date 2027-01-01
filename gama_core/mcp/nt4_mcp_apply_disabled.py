"""Extracted from gama_harness (_nt4_mcp_apply_disabled) into gama_core.mcp.nt4_mcp_apply_disabled; live harness context resolved at call time."""


def _nt4_mcp_apply_disabled(harness, mgr):
    """NATIVE_TOOLS_4_V1: disable preskace server (izbaci iz menadzera + tool_map)."""
    h = harness
    _mcp_is_mgr = h._mcp_is_mgr
    _nt4_mcp_disabled = h._nt4_mcp_disabled
    try:
        _dis = set(_nt4_mcp_disabled())
        if not _dis or not _mcp_is_mgr(mgr):
            return 0
        _n = 0
        for _sn in list(mgr.servers.keys()):
            if _sn not in _dis:
                continue
            _c = mgr.servers.pop(_sn, None)
            for _t, _s in list(mgr.tool_map.items()):
                if _s == _sn:
                    mgr.tool_map.pop(_t, None)
            try:
                if getattr(_c, "proc", None) is not None:
                    _c.proc.terminate()
            except Exception:
                pass
            _n += 1
        return _n
    except Exception:
        return 0

