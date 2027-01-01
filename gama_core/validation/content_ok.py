"""Extracted from gama_harness (gama_content_ok); live harness context resolved at call time."""


def content_ok(harness, path):
    """CONTENT_VERIFY_V1 (lesson: verification must look at CONTENT, not just existence).

    - .zip: valid archive + at least 1 member (testzip + namelist)
    - .xlsx: at least 1 sheet with at least 1 non-value cell; data_only=True -> VALUES, not formulas
    - .docx: at least 1 text paragraph or table
    - .py: ast.parse (syntax)
    - .json: json.load
    Other: size > 0 (called only after size check).
    Returns (ok: bool, reason: str).
    """
    h = harness
    json = h.json
    os = h.os
    try:
        _p = str(path or "")
        if not _p or not os.path.isfile(_p) or os.path.getsize(_p) == 0:
            return False, "file does not exist or is empty"
        _low = _p.lower()
        if _low.endswith(".zip"):
            import zipfile as _zf
            try:
                with _zf.ZipFile(_p) as _z:
                    _bad = _z.testzip()
                    _names = [n for n in _z.namelist() if n.strip() and not n.endswith("/")]
                    if _bad:
                        return False, "zip: ostecen clan %s" % _bad
                    if not _names:
                        return False, "zip: nema nijednog fajla"
                    return True, "zip ok (%d fajlova)" % len(_names)
            except Exception as _ze:
                return False, "zip: %s" % str(_ze)[:80]
        if _low.endswith(".xlsx"):
            try:
                import openpyxl as _ox
            except Exception:
                return True, "xlsx (openpyxl nema; samo velicina)"
            try:
                _wb = _ox.load_workbook(_p, data_only=True, read_only=True)
                _n = 0
                for _ws in _wb.worksheets:
                    for _row in _ws.iter_rows(values_only=True):
                        if any(_c not in (None, "") for _c in _row):
                            _n += 1
                            break
                _wb.close()
                if _n == 0:
                    return False, "xlsx: svi sheetovi prazni (nema vrijednosti)"
                return True, "xlsx ok (%d/%d sheetova sa podacima)" % (_n, len(_wb.sheetnames))
            except Exception as _xe:
                return False, "xlsx: %s" % str(_xe)[:80]
        if _low.endswith(".docx"):
            try:
                import docx as _dx
            except Exception:
                return True, "docx (python-docx nema; samo velicina)"
            try:
                _d = _dx.Document(_p)
                _par = [x for x in _d.paragraphs if str(x.text or "").strip()]
                if not _par and not len(_d.tables):
                    return False, "docx: prazan dokument (nema teksta ni tabela)"
                return True, "docx ok (%d paragrafa, %d tabela)" % (len(_par), len(_d.tables))
            except Exception as _de:
                return False, "docx: %s" % str(_de)[:80]
        if _low.endswith(".py"):
            try:
                import ast as _ast
                with open(_p, "r", encoding="utf-8", errors="replace") as _f:
                    _ast.parse(_f.read())
                return True, "py ok (sintaksa)"
            except Exception as _pe:
                return False, "py: %s" % str(_pe)[:80]
        if _low.endswith(".json"):
            try:
                with open(_p, "r", encoding="utf-8", errors="replace") as _f:
                    json.load(_f)
                return True, "json ok"
            except Exception as _je:
                return False, "json: %s" % str(_je)[:80]
        return True, "ok"
    except Exception as _e:
        return False, str(_e)[:100]


