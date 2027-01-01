"""Extracted from gama_harness (_profile_filter_tools) into gama_core.agent.profile_filter_tools; live harness context resolved at call time."""


def _profile_filter_tools(harness, tools, text=None, profile=None):
    """PROFILE_TOOL_FILTER_V1: filter SCHEMAS by profile (business/general unchanged).
    Applied in /chat and /job (same run_agent) and in /mcp/tools?profile=code."""
    h = harness
    _GENERAL_BLOCK_TOOLS = h._GENERAL_BLOCK_TOOLS
    _profile = h._profile
    _profile_machine_requested = h._profile_machine_requested
    _profile_norm = h._profile_norm
    _profile_tool_blocked = h._profile_tool_blocked
    _tool_canon = h._tool_canon
    log = h.log
    try:
        prof = _profile_norm(profile) or _profile()
        if prof == "general":
            out = []
            dropped = 0
            for t in (tools or []):
                n = ((t.get("function") or {}).get("name")) if isinstance(t, dict) else None
                if n and _tool_canon(str(n)) in _GENERAL_BLOCK_TOOLS:
                    dropped += 1
                    continue
                out.append(t)
            if dropped:
                log("PROFILE_TOOL_FILTER_V1: general profil, sklonjeno %d poslovnih sema" % dropped)
            return out
        if prof != "code":
            return list(tools or [])
        if _profile_machine_requested(text):
            return list(tools or [])
        out = []
        drop = 0
        for t in (tools or []):
            n = ((t.get("function") or {}).get("name")) if isinstance(t, dict) else None
            if n and _profile_tool_blocked(n):
                drop += 1
                continue
            out.append(t)
        if drop:
            log("PROFILE_TOOL_FILTER_V1: code profil, sklonjeno %d masinskih sema" % drop)
        return out
    except Exception:
        return list(tools or [])

