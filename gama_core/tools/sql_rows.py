"""Extracted from gama_harness (_sql_rows) into gama_core.tools.sql_rows; live harness context resolved at call time."""


def _sql_rows(harness, q):
    h = harness
    _SQL_ROW_CACHE = h._SQL_ROW_CACHE
    _sql_evidence = h._sql_evidence
    mcp_call = h.mcp_call
    time = h.time
    _c = _SQL_ROW_CACHE.get(q)
    if _c and (time.time() - _c[0]) < 120:
        try:
            _sql_evidence("appdb", q, len(_c[1] or []), 0)
        except Exception:
            pass
        return _c[1]
    _t0 = time.time()
    r = mcp_call("sql", {"query": q, "db": "appdb"})
    res = r.get("result") if isinstance(r.get("result"), dict) else {}
    rows = (res.get("rows") or r.get("rows") or [])
    _err = (r.get("ok") is False) or (isinstance(res, dict) and res.get("ok") is False) or bool(r.get("err"))
    if not _err and rows:
        _SQL_ROW_CACHE[q] = (time.time(), rows)
        try:  # SQL_CACHE_CAP_V1: max 200, evict expired/najstariji
            if len(_SQL_ROW_CACHE) > 200:
                _nowc = time.time()
                for _k in [k for k, v in list(_SQL_ROW_CACHE.items()) if _nowc - float(v[0]) > 120]:
                    _SQL_ROW_CACHE.pop(_k, None)
                while len(_SQL_ROW_CACHE) > 200:
                    _oldk = min(_SQL_ROW_CACHE, key=lambda k: float(_SQL_ROW_CACHE[k][0]))
                    _SQL_ROW_CACHE.pop(_oldk, None)
        except Exception:
            pass
        try:  # ANALYTICS_EVIDENCE_V1: DB fastpath must provide evidence_sources (test_07).
            _sql_evidence("appdb", q, len(rows), int((time.time() - _t0) * 1000))
        except Exception:
            pass
    return rows

