"""Extracted from gama_harness (_hook_events) into gama_core.hooks.hook_events; live harness context resolved at call time."""


def _hook_events(harness, args):
    h = harness
    a = args or {}
    act = str(a.get("action") or "list").lower()
    try:
        import gama_hooks as _hk
        if act == "list":
            return {"ok": True, "events": list(_hk.EVENTS), "hooks": _hk.load_hooks()}
        if act == "emit":
            ev = str(a.get("event") or "")
            if not _hk.is_valid_event(ev):
                return {"ok": False, "err": "unknown event: %s" % ev}
            return _hk.emit(ev, a.get("payload") or {})
        return {"ok": False, "err": "unknown action: %s" % act}
    except Exception as e:
        return {"ok": False, "err": "hook_events: %s" % str(e)[:200]}

