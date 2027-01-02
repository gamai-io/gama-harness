"""Extracted from gama_harness (_code_index) into gama_core.tools.code_index; live harness context resolved at call time."""
import os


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
                                  max_files=int(a.get("max_files") or os.environ.get("GAMA_CODEINDEX_MAX_FILES", "0") or 0))
        if act == "search":
            return _ci.search(_dpath,
                              str(a.get("query") or ""), k=int(a.get("k") or 10),
                              include=a.get("include"), exclude=a.get("exclude"),
                              symbol=a.get("symbol"))
        if act == "context":
            _q = str(a.get("query") or "").strip()
            if not _q:
                return {"ok": False, "err": "query je obavezan"}
            try:
                import gama_rag_hybrid as _rh
                _ac = _rh.auto_context(_q, path=_dpath, k=int(a.get("k") or 5),
                                       max_chars=int(a.get("max_chars") or 4000))
                if isinstance(_ac, dict) and _ac.get("ok"):
                    return _ac
            except Exception:
                pass
            _hits = _ci.search(_dpath, _q, k=int(a.get("k") or 5))
            _txt = "\n".join("%s:%s: %s" % (h.get("file"), h.get("line"), h.get("snippet", ""))
                             for h in (_hits or [])[:5])
            return {"ok": True, "text": _txt, "results": list(_hits or []), "modes": ["lexical"],
                    "root": _dpath}
        if act == "stats":
            return _ci.stats(a.get("db"))
        if act == "prune":
            return _ci.prune(a.get("db"), keep_files=int(a.get("keep_files") or 0),
                             max_db_mb=int(a.get("max_db_mb") or 200))
        return {"ok": False, "err": "unknown action: %s" % act}
    except Exception as e:
        return {"ok": False, "err": "code_index: %s" % str(e)[:200]}

