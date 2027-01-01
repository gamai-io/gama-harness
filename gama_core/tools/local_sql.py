"""Extracted from gama_harness (gama_local_sql); live harness context resolved at call time."""


def local_sql(harness, q, db="appdb"):
    h = harness
    _SQL_CONN = h._SQL_CONN
    _local_sql_inner = h._local_sql_inner
    _sql_evidence = h._sql_evidence
    _sql_transient = h._sql_transient
    log = h.log
    os = h.os
    time = h.time
    # SQL_BOUNDED_V1 (2026-10-15): SQL runs in a thread with HARD timeout so it NEVER blocks the harness.
    import threading as _th
    try:
        _to = float(os.environ.get("GAMA_SQL_TIMEOUT_S", "20") or 20)
    except Exception:
        _to = 20.0
    try:
        _retries = max(0, int(os.environ.get("GAMA_SQL_RETRIES", "1") or 1))
    except Exception:
        _retries = 1
    try:
        _sleep = float(os.environ.get("GAMA_SQL_RETRY_SLEEP", "0.3") or 0.3)
    except Exception:
        _sleep = 0.3
    _sql_t0 = time.time()  # EVIDENCE_V1 (FIX33): ms za evidence_sources
    _last = None
    for _try in range(_retries + 1):
        _out = {}
        def _work():
            try:
                _out["r"] = _local_sql_inner(q, db)
            except Exception as _e:
                _out["r"] = {"ok": False, "err": str(_e)[:80]}
        _t = _th.Thread(target=_work, daemon=True)
        _t.start(); _t.join(_to)
        if _t.is_alive():
            _last = {"ok": False, "err": "SQL timeout (server nedostupan)", "via": "local_sql"}
            try:
                _lk = _SQL_CONN.get("lock")
                if _lk is not None and _lk.acquire(timeout=0.2):
                    try:
                        _c = _SQL_CONN.get("conn")
                        if _c is not None:
                            try:
                                _c.close()
                            except Exception:
                                pass
                            _SQL_CONN["conn"] = None
                    finally:
                        _lk.release()
                else:
                    _SQL_CONN["broken"] = True
            except Exception:
                pass
        else:
            _last = _out.get("r")
        if not _sql_transient(_last):
            try:
                if isinstance(_last, dict) and _last.get("ok") and _last.get("rows") is not None:
                    _sql_evidence(db, q, len(_last.get("rows") or []), int((time.time() - _sql_t0) * 1000))
            except Exception:
                pass
            return _last
        if _try < _retries:
            log("SQL_RETRY_V1: pokusaj %d/%d (%s)" % (_try + 2, _retries + 1,
                                                      str((_last or {}).get("err") or "None")[:80]))
            time.sleep(_sleep)
    try:
        if isinstance(_last, dict) and _last.get("ok") and _last.get("rows") is not None:
            _sql_evidence(db, q, len(_last.get("rows") or []), int((time.time() - _sql_t0) * 1000))
    except Exception:
        pass
    return _last


