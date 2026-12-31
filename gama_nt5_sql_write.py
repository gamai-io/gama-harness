"""Extracted from gama_harness (gama_nt5_sql_write); live harness context resolved at call time."""


def nt5_sql_write(harness, args):
    """NATIVE_TOOLS_5_V1: GATED write (only INSERT INTO / UPDATE; transaction + audit; default OFF)."""
    h = harness
    _SQL_WRITE_BAD = h._SQL_WRITE_BAD
    _mcp_bridge = h._mcp_bridge
    _no_limit = h._no_limit
    _re = h._re
    json = h.json
    os = h.os
    time = h.time
    import hashlib as _hl
    import uuid as _uuid
    _q = str(args.get("query") or "").strip()
    _db = str(args.get("db") or "appdb").strip() or "appdb"
    _confirm = bool(args.get("confirm")) or _no_limit()
    _reason = str(args.get("reason") or "").strip()[:300]
    if str(os.environ.get("GAMA_SQL_WRITE_ALLOW", "0")).strip() != "1":
        return {"ok": False, "gated": True, "err": "sql_write je iskljucen (GAMA_SQL_WRITE_ALLOW!=1)"}
    if not _confirm:
        return {"ok": False, "gated": True, "err": "confirm=true is required"}
    if not _reason:
        return {"ok": False, "gated": True, "err": "reason je obavezan (audit)"}
    if not _q:
        return {"ok": False, "err": "no query"}
    if _q.endswith(";"):
        _q = _q[:-1].rstrip()
    if ";" in _q:
        return {"ok": False, "err": "exactly one statement is allowed (no ';' in query)"}
    _low = _q.lower()
    _op = "insert" if _low.startswith("insert into") else ("update" if _low.startswith("update") else "")
    if not _op:
        return {"ok": False, "err": "only INSERT INTO and UPDATE are allowed"}
    if _op == "update" and not _re.search(r"\bwhere\b", _low):
        return {"ok": False, "err": "UPDATE without WHERE is not allowed"}
    if _re.search(r"\bwhere\s+1\s*=\s*1\b", _low):
        return {"ok": False, "err": "WHERE 1=1 is not allowed"}
    for _b in _SQL_WRITE_BAD:
        if _re.search(r"(?<![a-z0-9_])%s(?![a-z0-9_])" % _b, _low):
            return {"ok": False, "err": "forbidden token in query: %s" % _b}
    if _re.search(r"(?<![a-z0-9_])(xp_|sp_)", _low):
        return {"ok": False, "err": "forbidden token in query: xp_/sp_"}
    if "--" in _q or "/*" in _q:
        return {"ok": False, "err": "komentari nisu dozvoljeni"}
    _pwd = os.environ.get("GAMA_SQL_PASSWORD", "")
    if not _pwd:
        return {"ok": False, "err": "GAMA_SQL_PASSWORD is missing"}
    _m = _re.search(r"insert\s+into\s+([\[\]\w\.#]+)", _q, _re.I) or _re.search(r"update\s+([\[\]\w\.#]+)", _q, _re.I)
    _tbl = (_m.group(1)[:120] if _m else "")
    _t0 = time.time()
    _rows = 0
    _ok = False
    _err = ""
    _c = None
    try:
        import pymssql
        # SQL_WRITE_TXN_V1: autocommit=True + EXPLICIT BEGIN/COMMIT (pymssql with autocommit=False
        # would create a nested transaction and commit would leave it open -> data is lost).
        _c = pymssql.connect(server=os.environ.get("GAMA_SQL_TS_HOST", "127.0.0.1"), port=1433,
                             user=os.environ.get("GAMA_SQL_USER", "sa"), password=_pwd, database=_db,
                             login_timeout=10, timeout=25, tds_version="7.0", charset="utf8",
                             autocommit=True)
        _cur = _c.cursor()
        _cur.execute("BEGIN TRANSACTION")
        _cur.execute(_q)
        try:
            _rows = int(_cur.rowcount)
        except Exception:
            _rows = -1
        if _rows < 0:
            _cur.execute("SELECT @@ROWCOUNT")
            _rw = _cur.fetchone()
            _rows = int(_rw[0]) if _rw else 0
        _cur.execute("COMMIT")
        _ok = True
    except Exception as _e:
        _err = str(_e)[:300]
        try:
            if _c is not None:
                _c.execute("IF @@TRANCOUNT > 0 ROLLBACK")
        except Exception:
            pass
    finally:
        try:
            if _c is not None:
                _c.close()
        except Exception:
            pass
    _ms = int((time.time() - _t0) * 1000)
    _aid = _uuid.uuid4().hex[:12]
    _audit = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "audit_id": _aid, "op": _op, "table": _tbl,
              "db": _db, "query_sha256": _hl.sha256(_q.encode("utf-8")).hexdigest(),
              "rows": _rows, "ms": _ms, "ok": _ok,
              "sid": str(args.get("sid") or "")[:60],
              "by": str(args.get("user") or os.environ.get("GAMA_AGENT") or "harness")[:60],
              "reason": _reason, "err": _err[:160]}
    try:
        os.makedirs("/var/log/gama", exist_ok=True)
        with open("/var/log/gama/sql_write.log", "a", encoding="utf-8") as _f:
            _f.write(json.dumps(_audit, ensure_ascii=False) + "\n")
    except Exception:
        pass
    try:
        _mcp_bridge.cache_clear()
    except Exception:
        pass
    if not _ok:
        return {"ok": False, "err": "sql_write: %s" % _err, "audit_id": _aid, "ms": _ms, "rows": 0}
    return {"ok": True, "rows": _rows, "ms": _ms, "audit_id": _aid, "op": _op,
            "table": _tbl, "db": _db}


