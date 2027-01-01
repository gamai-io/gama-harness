"""Extracted from gama_harness (_read_tier_filter_tools) into gama_core.agent.read_tier_filter_tools; live harness context resolved at call time."""


def _read_tier_filter_tools(harness, tools, envelope):
    """CONTEXT_COMPRESSION_WIRING_V1: in the read tier, remove mutating tools from the offer.

    Gate 1 said the request is read-only; Gate 2 blocks them anyway, so they don't
    need to be sent to the model. Fail-open: without envelope/tier return the list untouched.
    """
    h = harness
    _MUTATING = h._MUTATING
    _tool_canon = h._tool_canon
    try:
        if not isinstance(envelope, dict) or envelope.get("tier") != "READ":
            return list(tools or [])
        try:
            import gama_decision_l0 as _D0c
            _mut = set(getattr(_D0c, "MUTATING_TOOLS", ()) or ()) | set(_MUTATING)
        except Exception:
            _mut = set(_MUTATING)
        return [t for t in (tools or [])
                if _tool_canon((t.get("function") or {}).get("name")) not in _mut]
    except Exception:
        return list(tools or [])

