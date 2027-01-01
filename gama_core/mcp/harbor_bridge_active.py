"""Extracted from gama_harness (_harbor_bridge_active) into gama_core.mcp.harbor_bridge_active; live harness context resolved at call time."""


def _harbor_bridge_active(harness, sid=None):
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _HARBOR_BRIDGE_BY_SID = h._HARBOR_BRIDGE_BY_SID
    _HARBOR_BRIDGE_MODE_V = h._HARBOR_BRIDGE_MODE_V
    _HARBOR_BRIDGE_V = h._HARBOR_BRIDGE_V
    _cur_sid_any = h._cur_sid_any
    try:
        if bool(_HARBOR_BRIDGE_MODE_V.get()):
            return True
        if str(_HARBOR_BRIDGE_V.get() or "").strip():
            return True
        _s = str(sid or _cur_sid_any() or _CUR_SID_V.get() or "")
        if _s and _s.startswith("harbor-"):
            return True
        if _s and str(_HARBOR_BRIDGE_BY_SID.get(_s, "") or "").strip():
            return True
    except Exception:
        pass
    return False

