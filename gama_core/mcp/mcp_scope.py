"""Extracted from gama_harness (_mcp_scope) into gama_core.mcp.mcp_scope; live harness context resolved at call time."""


def _mcp_scope(harness, args):
    h = harness
    a = args or {}
    act = str(a.get("action") or "list").lower()
    root = str(a.get("root") or ".")
    try:
        import gama_mcp_scopes as _ms
        if act in ("list", "scopes"):
            return {"ok": True, "scopes": _ms.list_scopes(root)}
        if act == "pending":
            return _ms.load(root)
        if act == "approve":
            return _ms.approve(root, str(a.get("name") or ""), str(a.get("scope") or "local"))
        return {"ok": False, "err": "unknown action: %s" % act}
    except Exception as e:
        return {"ok": False, "err": "mcp_scope: %s" % str(e)[:200]}

