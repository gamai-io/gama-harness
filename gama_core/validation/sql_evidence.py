"""Extracted from gama_harness (_sql_evidence) into gama_core.validation.sql_evidence; live harness context resolved at call time."""


def _sql_evidence(harness, db, query, rows, ms):
    """EVIDENCE_V1: jedan SQL dokaz {type:'sql',db,query,rows,ms}."""
    h = harness
    _EVID_TLS = h._EVID_TLS
    try:
        rec = {"type": "sql", "db": str(db or "appdb"), "query": str(query or "")[:1000],
               "rows": int(rows or 0), "ms": int(ms or 0)}
        try:
            src = getattr(_EVID_TLS, "src", None)
            if isinstance(src, list):
                src.append(rec)
                if len(src) > 32:
                    del src[:-32]
        except Exception:
            pass
        return rec
    except Exception:
        return {"type": "sql", "db": str(db or "appdb"), "query": str(query or "")[:1000],
                "rows": int(rows or 0), "ms": int(ms or 0)}

