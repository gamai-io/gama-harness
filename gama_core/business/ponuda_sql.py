"""Extracted from gama_harness (_ponuda_sql) into gama_core.business.ponuda_sql; live harness context resolved at call time."""


def _ponuda_sql(harness, q, db="appdb"):
    h = harness
    _ponuda_norm = h._ponuda_norm
    log = h.log
    mcp_call = h.mcp_call
    try:
        r = mcp_call("sql", {"query": q, "db": db})
        _rr = r.get("result") if isinstance(r, dict) else None
        rows = (_rr.get("rows") if isinstance(_rr, dict) else None) or (r.get("rows") if isinstance(r, dict) else None) or []
        return [tuple(_ponuda_norm(c) for c in row) for row in rows]
    except Exception as e:
        log("PONUDA_SQL greska: %s" % str(e)[:120])
        return []

