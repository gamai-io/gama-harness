"""Extracted from gama_harness (_agent_types_all) into gama_core.agent.agent_types_all; live harness context resolved at call time."""


def _agent_types_all(harness):
    """CUSTOM_AGENTS_V1: built-in agent types + project/user agents/*.md definitions."""
    h = harness
    _AGENT_TYPES = h._AGENT_TYPES
    out = [dict(x) for x in _AGENT_TYPES]
    try:
        import gama_agent_defs as _AD
        _custom = _AD.as_agent_types()
    except Exception:
        _custom = []
    if not _custom:
        return out
    by = {str(x.get("type") or "").lower(): x for x in out if isinstance(x, dict)}
    for _c in _custom:
        if isinstance(_c, dict) and str(_c.get("type") or "").strip():
            _k = str(_c.get("type")).lower()
            if _k in by:
                continue  # CUSTOM_AGENT_NO_SHADOW_V1: project/user agents must not override built-in types
            out.append(dict(_c))
            by[_k] = out[-1]
    return out

