"""Extracted from gama_harness (gama_nt6_sql_schema); live harness context resolved at call time."""


def nt6_sql_schema(harness, args):
    """NATIVE_TOOLS_6_V1: INFORMATION_SCHEMA (read-only), via existing _local_sql."""
    h = harness
    _local_sql = h._local_sql
    _re = h._re
    _db = str(args.get("db") or "appdb").strip() or "appdb"
    if not _re.match(r"^[A-Za-z0-9_]+$", _db):
        return {"ok": False, "err": "invalid db"}
    _tbl = str(args.get("table") or "").strip()
    if _tbl:
        if not _re.match(r"^[A-Za-z0-9_@#$ .]+$", _tbl):
            return {"ok": False, "err": "invalid table"}
        _q = ("SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE, CHARACTER_MAXIMUM_LENGTH, "
              "NUMERIC_PRECISION, NUMERIC_SCALE, ORDINAL_POSITION FROM INFORMATION_SCHEMA.COLUMNS "
              "WHERE TABLE_NAME = '%s' ORDER BY ORDINAL_POSITION" % _tbl.replace("'", "''"))
        _r = _local_sql(_q, _db)
        if not isinstance(_r, dict):
            return {"ok": False, "err": "SQL nedostupan (local_sql vratio None)"}
        if not _r.get("ok"):
            return {"ok": False, "err": str(_r.get("err") or "SQL greska")[:200], "via": _r.get("via")}
        _cols = []
        for _row in (_r.get("rows") or []):
            _v = list(_row) + [None] * 7
            _cols.append({"name": _v[0], "type": _v[1], "nullable": (str(_v[2]).upper() == "YES"),
                          "max_len": _v[3], "precision": _v[4], "scale": _v[5],
                          "position": int(_v[6]) if str(_v[6] or "").isdigit() else None})
        if not _cols:
            return {"ok": False, "err": "table does not exist or has no columns: %s" % _tbl, "db": _db}
        return {"ok": True, "db": _db, "table": _tbl, "count": len(_cols), "columns": _cols}
    _q = ("SELECT TOP 40 t.TABLE_SCHEMA, t.TABLE_NAME, "
          "(SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS c WHERE c.TABLE_NAME = t.TABLE_NAME "
          "AND c.TABLE_SCHEMA = t.TABLE_SCHEMA) AS KOL "
          "FROM INFORMATION_SCHEMA.TABLES t WHERE t.TABLE_TYPE = 'BASE TABLE' ORDER BY t.TABLE_NAME")
    _r = _local_sql(_q, _db)
    if not isinstance(_r, dict):
        return {"ok": False, "err": "SQL nedostupan (local_sql vratio None)"}
    if not _r.get("ok"):
        return {"ok": False, "err": str(_r.get("err") or "SQL greska")[:200], "via": _r.get("via")}
    _tabs = []
    for _row in (_r.get("rows") or []):
        _v = list(_row) + [None] * 3
        _tabs.append({"schema": _v[0], "table": _v[1],
                      "columns": int(_v[2]) if str(_v[2] or "").isdigit() else None})
    return {"ok": True, "db": _db, "count": len(_tabs), "tables": _tabs}


