"""Extracted from gama_harness (_mcp_unknown) into gama_core.mcp.mcp_unknown; live harness context resolved at call time."""


def _mcp_unknown(harness, res):
    """MCP_UNKNOWN_V1: gateway/mcp_call writes the error into err OR text/say ('unknown tool')."""
    h = harness
    _re = h._re
    try:
        _blob = " ".join(str((res or {}).get(k) or "") for k in ("err", "text", "say", "message"))
        return bool(_re.search(r"(?i)(nepoznat|unknown).{0,24}(alat|tool)", _blob))
    except Exception:
        return False

