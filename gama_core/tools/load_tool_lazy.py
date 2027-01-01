"""Extracted from gama_harness (_load_tool_lazy) into gama_core.tools.load_tool_lazy; live harness context resolved at call time."""


def _load_tool_lazy(harness):
    """Load gama_tool_lazy (in the workspace or GAMA_TOOL_LAZY_DIR); None if missing."""
    h = harness
    _DEFERRED_MOD = h._DEFERRED_MOD
    log = h.log
    os = h.os
    sys = h.sys
    __file__ = h.__file__
    if _DEFERRED_MOD["loaded"]:
        return _DEFERRED_MOD["mod"]
    _DEFERRED_MOD["loaded"] = True
    _cand = os.path.dirname(os.path.abspath(__file__))
    _extra = str(os.path.expanduser(os.environ.get("GAMA_TOOL_LAZY_DIR", "~/.gamacodecode/workspace"))).strip()
    for _d in (_cand, _extra):
        try:
            if _d and _d not in sys.path:
                sys.path.append(_d)
        except Exception:
            pass
    try:
        import gama_tool_lazy as _gtl
        _DEFERRED_MOD["mod"] = _gtl
    except Exception as _e:
        _DEFERRED_MOD["mod"] = None
        try:
            log("DEFERRED_TOOLS_V1: gama_tool_lazy nije dostupan (%s)" % str(_e)[:120], "warn")
        except Exception:
            pass
    return _DEFERRED_MOD["mod"]

