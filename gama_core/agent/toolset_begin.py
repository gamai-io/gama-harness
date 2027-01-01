"""Extracted from gama_harness (_toolset_begin) into gama_core.agent.toolset_begin; live harness context resolved at call time."""


def _toolset_begin(harness, spec):
    """Set allowlist from raw spec; return (names|None, unknown)."""
    h = harness
    _TOOLSET_LAST = h._TOOLSET_LAST
    _TOOLSPEC_TLS = h._TOOLSPEC_TLS
    _toolset_parse = h._toolset_parse
    time = h.time
    names, unknown = _toolset_parse(spec)
    _TOOLSPEC_TLS.names = names
    _TOOLSPEC_TLS.unknown = unknown
    _TOOLSPEC_TLS.spec = spec
    try:  # TOOLSET_RAW_SYNC_V1: /mcp/call allowlist must reach subagent workers too
        _TOOLSPEC_TLS.raw = spec
    except Exception:
        pass
    _TOOLSET_LAST.update({"spec": (spec if not isinstance(spec, (list, tuple)) else list(spec)),
                          "names": sorted(names) if names else [],
                          "unknown": unknown, "ts": int(time.time())})
    return names, unknown

