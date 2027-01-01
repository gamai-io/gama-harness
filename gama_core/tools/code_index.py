"""Extracted from gama_harness (_code_index) into gama_core.tools.code_index; live harness context resolved at call time."""


def _code_index(harness, args):
    h = harness
    _default_tool_cwd = h._default_tool_cwd
    a = args or {}
    act = str(a.get("action") or "search").lower()
    try:
        import gama_codeindex as _ci
        _dpath = a.get("path") or _default_tool_cwd()
        if act == "index":
            return _ci.index_repo(_dpath,
                                  max_files=int(a.get("max_files") or 500))
        if act == "search":
            return _ci.search(_dpath,
                              str(a.get("query") or ""), k=int(a.get("k") or 10),
                              include=a.get("include"), exclude=a.get("exclude"),
                              symbol=a.get("symbol"))
        if act == "stats":
            return _ci.stats(a.get("db"))
        if act == "prune":
            return _ci.prune(a.get("db"), keep_files=int(a.get("keep_files") or 0),
                             max_db_mb=int(a.get("max_db_mb") or 200))
        return {"ok": False, "err": "unknown action: %s" % act}
    except Exception as e:
        return {"ok": False, "err": "code_index: %s" % str(e)[:200]}

