"""Extracted from gama_harness (gama_local_sql_inner); live harness context resolved at call time."""


def local_sql_inner(harness, q, db="appdb"):
    h = harness
    _SQL_CONN = h._SQL_CONN
    _SQL_SCHEMA_HINT = h._SQL_SCHEMA_HINT
    _sql_guard = h._sql_guard
    _u8 = h._u8
    log = h.log
    os = h.os
    pwd = os.environ.get("GAMA_SQL_PASSWORD", "")
    if not pwd:
        return None
    q = str(q or "").strip(); db = str(db or "appdb").strip().lower(); db = db if db in ("appdb", "appdb2", "appdb3", "appdb4") else "appdb"
    _okq, _qerr = _sql_guard(q)  # SQL_STRICT_GUARD_V1
    if not _okq:
        return {"ok": False, "err": "SQL odbijen: " + _qerr, "via": "local_sql"}
    try:
        import pymssql
        with _SQL_CONN["lock"]:
            if _SQL_CONN.get("broken"):
                _SQL_CONN["conn"] = None
                _SQL_CONN["broken"] = False
            c = _SQL_CONN["conn"]
            if c is not None:
                try:
                    _cu = c.cursor(); _cu.execute("SELECT 1"); _cu.fetchall()
                except Exception:
                    try:
                        c.close()
                    except Exception:
                        pass
                    c = None
            if c is None:
                c = pymssql.connect(server=os.environ.get("GAMA_SQL_TS_HOST", "127.0.0.1"), port=1433,
                                    user=os.environ.get("GAMA_SQL_USER", "sa"), password=pwd, database=db,
                                    login_timeout=int(os.environ.get("GAMA_SQL_LOGIN_TIMEOUT", "10") or 10),
                                    timeout=int(os.environ.get("GAMA_SQL_QUERY_TIMEOUT", "15") or 15),
                                    tds_version="7.0", charset="utf8")
                _SQL_CONN["conn"] = c
            (_SQL_CONN.get("db") != db) and c.cursor().execute("USE [%s]" % db); _SQL_CONN["db"] = db; cur = c.cursor(); cur.execute(q)
            cols = [d[0] for d in cur.description] if cur.description else []
            rows = cur.fetchall() if cur.description else []
            _n_all = len(rows); rows = [[_u8(x) if x is not None else None for x in r] for r in rows[:500]]  # UTF8_FIX_V1
            return {"ok": True, "rows": rows, "columns": cols, "truncated": _n_all > 500, "n_total": _n_all, "via": "local_sql"}
    except Exception as e:
        try:
            _SQL_CONN["conn"] = None
        except Exception:
            pass
        _msg = str(e)
        if ("Invalid column name" in _msg) or ("Invalid object name" in _msg) or ("Ambiguous column name" in _msg) or ("207" in _msg) or ("208" in _msg):
            return {"ok": False, "err": "SQL error:" + _msg[:160], "hint": _SQL_SCHEMA_HINT, "via": "local_sql"}
        log("LOCAL_SQL_V1 greska: %s" % _msg[:120])
        return {"ok": False, "err": "SQL error:" + _msg[:160], "via": "local_sql"}


