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
        try:  # CODEINDEX_FRESH_TOOL_V1 (batch193): env-gated watcher/autorefresh hooks
            _on = lambda n: str(os.environ.get(n) or "").strip().lower() in ("1", "true", "yes", "on")
            if _on("GAMA_CODEINDEX_WATCH"):
                _sw = getattr(_ci, "start_watcher", None)
                if callable(_sw):
                    _sw(_dpath, db_path=a.get("db"))
            if act in ("search", "context") and _on("GAMA_CODEINDEX_AUTOFRESH"):
                _ef = getattr(_ci, "ensure_fresh", None)
                if callable(_ef):
                    _ef(_dpath,
                        interval_s=float(os.environ.get("GAMA_CODEINDEX_REFRESH_S", "60") or 60),
                        db_path=a.get("db"),
                        max_files=int(a.get("max_files") or 0) or None)
        except Exception:
            pass
        if act == "index":
            _kw = {}
            if a.get("db"):
                _kw["db_path"] = a.get("db")
            return _ci.index_repo(_dpath,
                                  max_files=int(a.get("max_files") or os.environ.get("GAMA_CODEINDEX_MAX_FILES", "0") or 0),
                                  **_kw)
        if act == "search":
            _kw = {}
            if a.get("db"):
                _kw["db_path"] = a.get("db")
            return _ci.search(_dpath,
                              str(a.get("query") or ""), k=int(a.get("k") or 10),
                              include=a.get("include"), exclude=a.get("exclude"),
                              symbol=a.get("symbol"), **_kw)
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
            _kw = {}
            if a.get("db"):
                _kw["db_path"] = a.get("db")
            _hits = _ci.search(_dpath, _q, k=int(a.get("k") or 5), **_kw)
            _txt = "\n".join("%s:%s: %s" % (h.get("file"), h.get("line"), h.get("snippet", ""))
                             for h in (_hits or [])[:5])
            return {"ok": True, "text": _txt, "results": list(_hits or []), "modes": ["lexical"],
                    "root": _dpath}
        import inspect as _inspect
        def _ci_call_root(_fn, *args, **kw):
            try:
                _p = _inspect.signature(_fn).parameters
                if "root" in _p or any(x.kind == _inspect.Parameter.VAR_KEYWORD for x in _p.values()):
                    kw["root"] = _dpath
            except Exception:
                pass
            return _fn(*args, **kw)
        if act == "stats":
            return _ci_call_root(_ci.stats, a.get("db"))
        if act == "prune":
            return _ci_call_root(_ci.prune, a.get("db"),
                                 keep_files=int(a.get("keep_files") or 0),
                                 max_db_mb=int(a.get("max_db_mb") or 200))
        if act == "graph":
            _gf = getattr(_ci, "graph", None)
            if not callable(_gf):
                return {"ok": False, "err": "graph nije dostupan u code index modulu"}
            _kw = {}
            for _k in ("query", "symbol", "kind", "file", "module", "include",
                       "exclude", "limit", "max_rows", "deadline_ms"):
                if a.get(_k) is not None:
                    _kw[_k] = a.get(_k)
            if a.get("db"):
                _kw["db_path"] = a.get("db")
            try:
                return _gf(_dpath, **_kw)
            except TypeError:
                return _gf(_dpath)
        return {"ok": False, "err": "unknown action: %s" % act}
    except Exception as e:
        return {"ok": False, "err": "code_index: %s" % str(e)[:200]}

