"""Extracted from gama_harness (gama_nt_office_edit); live harness context resolved at call time."""


def nt_office_edit(harness, args):
    """NATIVE_TOOLS_2_V1: docx_append|docx_replace|xlsx_set|xlsx_append uz .bak kopiju."""
    h = harness
    _mcp_bridge = h._mcp_bridge
    _nt_cell_val = h._nt_cell_val
    _nt_in_roots = h._nt_in_roots
    _re = h._re
    os = h.os
    time = h.time
    import hashlib as _hl
    import shutil as _sh
    _p = str(args.get("path") or "").strip()
    _a = str(args.get("action") or "").strip().lower()
    if _a not in ("docx_append", "docx_replace", "xlsx_set", "xlsx_append"):
        return {"ok": False, "err": "action must be docx_append|docx_replace|xlsx_set|xlsx_append"}
    _rp = _nt_in_roots(_p)
    if not _rp:
        return {"ok": False, "code": 403, "err": "path is not in allowed roots: %s" % _p}
    if not os.path.isfile(_rp):
        return {"ok": False, "err": "file does not exist: %s" % _rp}
    _ext = os.path.splitext(_rp)[1].lower()
    if _a.startswith("docx") and _ext != ".docx":
        return {"ok": False, "err": "docx akcija trazi .docx (imam %s)" % _ext}
    if _a.startswith("xlsx") and _ext not in (".xlsx", ".xlsm"):
        return {"ok": False, "err": "xlsx akcija trazi .xlsx/.xlsm (imam %s)" % _ext}
    _bak = "%s.bak_office_%s" % (_rp, time.strftime("%H%M%S"))
    try:
        _sh.copy2(_rp, _bak)
    except Exception as _e:
        return {"ok": False, "err": "backup: %s" % str(_e)[:160]}
    _detail = {}
    try:
        if _a == "docx_append":
            _txt = str(args.get("text") or "")
            if not _txt.strip():
                return {"ok": False, "err": "text je obavezan za docx_append"}
            from docx import Document as _Doc
            _doc = _Doc(_rp)
            _n0 = len(_doc.paragraphs)
            for _ln in _txt.split("\n"):
                _doc.add_paragraph(_ln)
            _doc.save(_rp)
            _detail = {"paragraphs_added": len(_doc.paragraphs) - _n0}
        elif _a == "docx_replace":
            _old = str(args.get("old") or "")
            _new = str(args.get("new") or "")
            if not _old:
                return {"ok": False, "err": "old je obavezan za docx_replace"}
            from docx import Document as _Doc
            _doc = _Doc(_rp)
            _n = 0
            for _par in _doc.paragraphs:
                if _old in (_par.text or ""):
                    _par.text = (_par.text or "").replace(_old, _new)
                    _n += 1
            for _tbl in _doc.tables:
                for _row in _tbl.rows:
                    for _cell in _row.cells:
                        if _old in (_cell.text or ""):
                            _cell.text = (_cell.text or "").replace(_old, _new)
                            _n += 1
            if not _n:
                return {"ok": False, "err": "old text not found (nothing changed)",
                        "backup": _bak, "path": _rp}
            _doc.save(_rp)
            _detail = {"replacements": _n}
        elif _a == "xlsx_set":
            _cell = str(args.get("cell") or "").strip().upper()
            if not _re.match(r"^[A-Z]{1,3}[1-9][0-9]{0,6}$", _cell):
                return {"ok": False, "err": "cell must be e.g. B2 (got %r)" % _cell}
            _val = args.get("text")
            if _val is None:
                _val = args.get("new")
            from openpyxl import load_workbook as _lwb
            _wb = _lwb(_rp)
            _sh_name = str(args.get("sheet") or "").strip()
            if _sh_name:
                if _sh_name not in _wb.sheetnames:
                    return {"ok": False, "err": "sheet does not exist: %s (have %s)" % (_sh_name, _wb.sheetnames)}
                _ws = _wb[_sh_name]
            else:
                _ws = _wb.active
            _ws[_cell] = _nt_cell_val(_val)
            _wb.save(_rp)
            _detail = {"sheet": _ws.title, "cell": _cell, "value": _ws[_cell].value}
        else:  # xlsx_append
            _row = args.get("row")
            if _row is None:
                _row = args.get("text")
            if isinstance(_row, str):
                _rs0 = _row.strip()
                _row = ([x.strip() for x in _rs0.replace(";", "|").split("|")] if "|" in _rs0
                        else ([x.strip() for x in _rs0.split(",")] if _rs0 else []))
            if not isinstance(_row, (list, tuple)) or not _row:
                return {"ok": False, "err": "row (list) or text 'a|b|c' is required for xlsx_append"}
            from openpyxl import load_workbook as _lwb
            _wb = _lwb(_rp)
            _sh_name = str(args.get("sheet") or "").strip()
            if _sh_name:
                if _sh_name not in _wb.sheetnames:
                    return {"ok": False, "err": "sheet does not exist: %s (have %s)" % (_sh_name, _wb.sheetnames)}
                _ws = _wb[_sh_name]
            else:
                _ws = _wb.active
            _vals = [_nt_cell_val(x) for x in list(_row)]
            _ws.append(_vals)
            _wb.save(_rp)
            _detail = {"sheet": _ws.title, "row": _vals, "row_n": _ws.max_row}
    except Exception as _e:
        try:
            _sh.copy2(_bak, _rp)
        except Exception:
            pass
        return {"ok": False, "err": "office_edit: %s" % str(_e)[:200], "restored": True, "backup": _bak}
    try:
        with open(_rp, "rb") as _f:
            _sha = _hl.sha256(_f.read()).hexdigest()
    except Exception:
        _sha = ""
    try:
        _mcp_bridge.cache_clear()
    except Exception:
        pass
    return {"ok": True, "path": _rp, "action": _a, "sha256": _sha, "backup": _bak,
            "bytes": os.path.getsize(_rp) if os.path.exists(_rp) else 0,
            "detail": _detail, "url": "/download?path=%s" % _rp}


