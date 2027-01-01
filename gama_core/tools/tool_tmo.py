"""Extracted from gama_harness (_tool_tmo) into gama_core.tools.tool_tmo; live harness context resolved at call time."""


def _tool_tmo(harness, name, args=None):
    h = harness
    DEFAULT_TOOL_TMO = h.DEFAULT_TOOL_TMO
    _TOOL_TMO = h._TOOL_TMO
    _no_limit = h._no_limit
    _profile = h._profile
    _superadmin = h._superadmin
    os = h.os
    try:
        _base = int(_TOOL_TMO.get(str(name), DEFAULT_TOOL_TMO))
    except Exception:
        _base = DEFAULT_TOOL_TMO
    # LONG_TASK_TIMEOUT_V1: full/owner may explicitly ask for a longer timeout on any tool (args.timeout / timeout_s),
    # up to GAMA_TOOL_MAX_TIMEOUT (default 1800s; env can set 3600). This prevents premature kills of builds/tests/agents.
    try:
        if isinstance(args, dict):
            _want = int(args.get("timeout") or args.get("timeout_s") or 0)
            if _want > _base and (_superadmin() or _no_limit() or _profile() == "full"):
                try:
                    _cap_t = int(os.environ.get("GAMA_TOOL_MAX_TIMEOUT", "1800") or 1800)
                except Exception:
                    _cap_t = 1800
                return max(_base, min(_want, _cap_t))
    except Exception:
        pass
    return _base

