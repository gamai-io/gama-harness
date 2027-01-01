"""Extracted from gama_harness (_toolset_allowed) into gama_core.agent.toolset_allowed; live harness context resolved at call time."""


def _toolset_allowed(harness, name):
    h = harness
    _TOOLSPEC_TLS = h._TOOLSPEC_TLS
    _tool_canon = h._tool_canon
    _toolset_current = h._toolset_current
    _toolset_parse = h._toolset_parse
    ts = _toolset_current()
    if ts is None:
        # TOOLSET_RAW_FALLBACK_V1: P2/subagent paths may skip the early _TOOLSET_V setup;
        # always honor _TOOLSPEC_TLS.raw so explicit tools_deny/tools_allow cannot be bypassed.
        try:
            _raw_t = getattr(_TOOLSPEC_TLS, "raw", None)
            if _raw_t is not None:
                ts, _ = _toolset_parse(_raw_t)
        except Exception:
            ts = None
    if not ts:
        return True
    return _tool_canon(name) in ts

