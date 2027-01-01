"""Extracted from gama_harness (_mcp_server_known) into gama_core.mcp.mcp_server_known; live harness context resolved at call time."""


def _mcp_server_known(harness, name):
    """MCP_KNOWN_SERVERS_V1: known server names from introspect config, bridge stdio state, disabled list."""
    h = harness
    _mcp_bridge = h._mcp_bridge
    _nt4_mcp_disabled = h._nt4_mcp_disabled
    try:
        _want = str(name or "")
        if not _want:
            return False
        _names = set()
        try:
            import gama_introspect as _gik
            _names.update(str(x) for x in ((_gik._mcp_servers() or {}).get("names") or []))
        except Exception:
            pass
        try:
            if _mcp_bridge is not None:
                _sb = _mcp_bridge.servers()
                if isinstance(_sb, dict):
                    _ss = (_sb.get("stdio") or {}).get("servers")
                    if isinstance(_ss, dict):
                        _names.update(str(x) for x in _ss.keys())
        except Exception:
            pass
        try:
            _names.update(str(x) for x in (_nt4_mcp_disabled() or []))
        except Exception:
            pass
        return _want in _names
    except Exception:
        return False

