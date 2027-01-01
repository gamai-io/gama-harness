"""Extracted from gama_harness (_episode) into gama_core.runtime.episode; live harness context resolved at call time."""


def _episode(harness, args):
    h = harness
    a = args or {}
    act = str(a.get("action") or "search").lower()
    try:
        import gama_episodes as _ep
        if act == "add":
            return _ep.add(str(a.get("sid") or ""), str(a.get("role") or "user"),
                           str(a.get("text") or ""), tags=a.get("tags"), meta=a.get("meta"))
        if act == "search":
            return {"ok": True, "items": _ep.search(str(a.get("query") or ""),
                                                    k=int(a.get("k") or 5), sid=a.get("sid"))}
        if act == "recent":
            return {"ok": True, "items": _ep.recent(str(a.get("sid") or ""),
                                                    k=int(a.get("k") or 20))}
        if act == "stats":
            return _ep.stats()
        if act == "prune":
            return _ep.prune(keep_days=int(a.get("keep_days") or 90))
        return {"ok": False, "err": "unknown action: %s" % act}
    except Exception as e:
        return {"ok": False, "err": "episode: %s" % str(e)[:200]}

