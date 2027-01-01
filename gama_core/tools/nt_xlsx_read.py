"""Extracted from gama_harness (gama_nt_xlsx_read); live harness context resolved at call time."""


def nt_xlsx_read(harness, args):
    """XLSX_READ_TOOL_V1: openpyxl (read_only) -> header + redovi (JSON-safe)."""
    h = harness
    _nt_in_roots = h._nt_in_roots
    os = h.os
    _p = str(args.get("path") or "").strip()
    p = _nt_in_roots(_p)
    if not p or not os.path.isfile(p):
        return {"ok": False, "code": (403 if not p else 404), "err": "XLSX not allowed or does not exist: %s" % _p}
    try:
        mr = max(1, min(2000, int(args.get("max_rows") or 200)))
    except Exception:
        mr = 200
    try:
        import openpyxl as _ox
        wb = _ox.load_workbook(p, read_only=True, data_only=True)
    except Exception as _e:
        return {"ok": False, "err": "openpyxl: %s" % str(_e)[:200]}

    def _cell(v):
        if v is None or isinstance(v, (int, float, str, bool)):
            return "" if v is None else v
        return str(v)

    sheets = list(wb.sheetnames)
    sh = str(args.get("sheet") or "").strip() or (sheets[0] if sheets else "")
    if sh not in sheets:
        try:
            wb.close()
        except Exception:
            pass
        return {"ok": False, "err": "no sheet '%s' (available: %s)" % (sh, ", ".join(sheets))}
    ws = wb[sh]
    header, rows = [], []
    try:
        for _i, _row in enumerate(ws.iter_rows(values_only=True)):
            _vals = [_cell(v) for v in _row]
            if _i == 0:
                header = _vals
            else:
                rows.append(_vals)
            if _i >= mr:
                break
    finally:
        try:
            wb.close()
        except Exception:
            pass
    return {"ok": True, "path": p, "sheet": sh, "sheets": sheets, "header": header,
            "rows": rows, "count": len(rows), "truncated": len(rows) >= mr}


