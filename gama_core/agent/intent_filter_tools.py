"""Extracted from gama_harness (_intent_filter_tools) into gama_core.agent.intent_filter_tools; live harness context resolved at call time."""


def _intent_filter_tools(harness, tools, sid=None):
    h = harness
    _cur_user = h._cur_user
    _external_profile = h._external_profile
    _harbor_bridge_active = h._harbor_bridge_active
    _intent_allow_write = h._intent_allow_write
    _intent_get = h._intent_get
    _no_limit = h._no_limit
    _superadmin = h._superadmin
    if _external_profile():
        return list(tools or [])
    """INTENT_TOOL_FILTER_V1: bez allow_write -> mutirajuci alati nisu ni u semi."""
    try:
        if _harbor_bridge_active(sid):
            return tools
        if _no_limit() or _superadmin(sid):
            return tools
        if _intent_allow_write(sid=sid):
            return tools
        import gama_turnplan as _TPf
        _out = [t for t in (tools or [])
                if str((t.get("function") or {}).get("name") or "") not in _TPf.WRITE_TOOLS]
        # NO_WRITE_BRAIN_V1 (2026-12-15, live audit D4): "no new writes" -> not even memory_write.
        try:
            _pl = _intent_get(sid)
            _txt = ""
            if isinstance(_pl, dict):
                _txt = str(_pl.get("_text") or "")
            if not _txt:
                _txt = str(_cur_user() or "")
            if _TPf.forbids_writes(_txt):
                _out = [t for t in _out
                        if str((t.get("function") or {}).get("name") or "") != "memory_write"]
        except Exception:
            pass
        return _out
    except Exception:
        return tools

