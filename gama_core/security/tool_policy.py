"""Extracted from gama_harness (tool_policy) into gama_core.security.tool_policy; live harness context resolved at call time."""


def tool_policy(harness, args=None):
    h = harness
    POLICY_FILE = h.POLICY_FILE
    _POLICY_ERR = h._POLICY_ERR
    _POLICY_MTIME = h._POLICY_MTIME
    _policy_action = h._policy_action
    _policy_load = h._policy_load
    _tool_canon = h._tool_canon
    a = args if isinstance(args, dict) else {}
    action = str(a.get("action") or "list").strip().lower()
    if action == "reload":
        pol = _policy_load(force=True)
        return {"ok": not bool(_POLICY_ERR["v"]), "action": "reload", "path": POLICY_FILE,
                "policy": dict(pol), "err": _POLICY_ERR["v"] or None}
    if action in ("list", "show", "get"):
        pol = _policy_load()
        return {"ok": True, "action": "list", "path": POLICY_FILE, "mtime": _POLICY_MTIME["v"],
                "policy": dict(pol), "err": _POLICY_ERR["v"] or None}
    if action in ("check", "test", "eval"):
        t = str(a.get("tool") or a.get("name") or "").strip()
        aa = a.get("args")
        if not isinstance(aa, dict):
            aa = {}
        if not t and a.get("cmd"):
            t, aa = "run", {"cmd": a.get("cmd")}
        if not t and a.get("query"):
            t, aa = "sql", {"query": a.get("query")}
        if not t:
            return {"ok": False, "err": "tool (ili cmd) je obavezan za check"}
        res = _policy_action(_tool_canon(t), aa)
        res["ok"] = True
        res["requested_tool"] = t
        return res
    return {"ok": False, "err": "unknown policy action '%s' (list|check|reload)" % action}

