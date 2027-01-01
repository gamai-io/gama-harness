"""Extracted from gama_harness (tool_managed_policy) into gama_core.security.tool_managed_policy; live harness context resolved at call time."""


def tool_managed_policy(harness, args=None):
    h = harness
    _MANAGED = h._MANAGED
    _managed_action = h._managed_action
    _managed_load = h._managed_load
    _managed_path = h._managed_path
    a = args if isinstance(args, dict) else {}
    _act = str(a.get("action") or "status").strip().lower()
    if _act in ("reload", "status", "list"):
        pol, err = _managed_load(force=(_act == "reload"))
        return {"ok": not bool(err), "action": _act, "path": _managed_path(),
                "mtime": _MANAGED["mtime"], "policy": pol, "err": err or None}
    if _act in ("check", "test"):
        return {"ok": True, "result": _managed_action(str(a.get("tool") or ""), a.get("args") or {})}
    return {"ok": False, "err": "unknown action (status|reload|check)"}

