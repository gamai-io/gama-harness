"""Extracted from gama_harness (_market) into gama_core.business.market; live harness context resolved at call time."""


def _market(harness, args):
    h = harness
    a = args or {}
    act = str(a.get("action") or "list").lower()
    try:
        import gama_market as _mk
        if act == "list":
            return _mk.list()
        if act == "search":
            return _mk.search(str(a.get("query") or ""))
        if act == "install":
            return _mk.install(str(a.get("src") or ""), name=a.get("name"),
                               force=bool(a.get("force")))
        if act == "uninstall":
            return _mk.uninstall(str(a.get("name") or ""))
        if act == "info":
            return _mk.info(str(a.get("name") or ""))
        return {"ok": False, "err": "unknown action: %s" % act}
    except Exception as e:
        return {"ok": False, "err": "market: %s" % str(e)[:200]}

