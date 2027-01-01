"""Extracted from gama_harness (_intent_allow_write) into gama_core.agent.intent_allow_write; live harness context resolved at call time."""


def _intent_allow_write(harness, text=None, sid=None):
    h = harness
    _cur_sid_any = h._cur_sid_any
    _intent_get = h._intent_get
    _intent_plan = h._intent_plan
    _no_limit = h._no_limit
    _product_desktop = h._product_desktop
    _superadmin = h._superadmin
    try:
        if _product_desktop() or _superadmin(sid) or _no_limit():
            return True
        _p = _intent_plan(text=text, sid=sid) or _intent_get(sid)
        if not _p:
            try:
                _p = _intent_get(str(_cur_sid_any() or ""))
            except Exception:
                _p = None
        if not _p:
            return True
        return bool(_p.get("allow_write"))
    except Exception:
        return True

