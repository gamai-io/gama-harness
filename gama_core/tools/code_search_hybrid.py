"""Extracted from gama_harness (_code_search_hybrid) into gama_core.tools.code_search_hybrid; live harness context resolved at call time."""


def _code_search_hybrid(harness, args):
    """CODE_SEARCH_HYBRID_V1: read-only BM25+embed RRF code search."""
    h = harness
    WORKDIR = h.WORKDIR
    _cwd_effective = h._cwd_effective
    _external_profile = h._external_profile
    os = h.os
    a = args or {}
    q = str(a.get("query") or a.get("q") or "").strip()
    try:
        k = int(a.get("k") or 10)
    except (TypeError, ValueError):
        k = 10
    p = a.get("path") or (_cwd_effective() if _external_profile() else (os.environ.get("GAMA_WORKDIR") or WORKDIR))
    if not q:
        return {"ok": False, "err": "query je obavezan"}
    try:
        import gama_rag_hybrid as _rh
        return _rh.search(q, k=k, path=p)
    except Exception as e:
        return {"ok": False, "err": "code_search_hybrid: %s" % str(e)[:200]}

