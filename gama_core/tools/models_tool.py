"""Extracted from gama_harness (_models_tool) into gama_core.tools.models_tool; live harness context resolved at call time."""


def _models_tool(harness, args):
    h = harness
    a = args or {}
    act = str(a.get("action") or "list").lower()
    try:
        import gama_models as _gm
        if act == "list":
            return _gm.catalog()
        if act == "search":
            return _gm.search(str(a.get("query") or ""), int(a.get("limit") or 20))
        return {"ok": False, "err": "unknown action: %s" % act}
    except Exception as e:
        return {"ok": False, "err": "models: %s" % str(e)[:200]}

