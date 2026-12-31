"""Extracted from gama_harness (gama_try_fast_doc); live harness context resolved at call time."""


def try_fast_doc(harness, text):
    h = harness
    _fastcheck = h._fastcheck
    _fastpath_off = h._fastpath_off
    _re = h._re
    log = h.log
    make_doc = h.make_doc
    if _fastpath_off():
        return None
    try:
        raw = text or ""
        t = _fastcheck(raw).lower()
        if not any(w in t for w in ("word", "docx", "excel", "xlsx", "dokument", "tabel")):
            return None
        if not any(w in t for w in ("napravi", "kreiraj", "napisi", "generisi")):
            return None
        if any(w in t for w in ("kupac", "kupc", "ponud", "faktur", "artik", "sql", "baz", "cijen", "zalih", "skil", "person", "racun",
                                 "prodaj", "promet", "analiz", "izvje", "period", "mjesec", "top ")):
            return None
        if any(w in t for w in ("funkcij", "endpoint", "pytest", "test_app", "app.py", "refactor", "skript", " kod", "koda", "bugfix", "merge_sort")):
            return None  # DOC_NE_HVATAJ_CODING: coding zadatak ide agentu (dokument je sekundaran)
        _qm = _re.search(r"[\"'“”]([^\"'“”\n]{3,80})[\"'“”]", raw) or _re.search(r"(?:naslov(?:om)?|naziv)\s*[:\-]?\s*([^\n,;]{3,80})", raw, _re.I)
        _cols = _re.search(r"kolon(?:e|ama|a)?\s*[:\-]?\s*([^\n;]+?)(?:\s+i\s+redov|\s+redov|$)", raw, _re.I)
        _rows = _re.search(r"redov(?:i|ima|e)?\s*[:\-]?\s*([^\n]+)$", raw, _re.I)
        if not _qm and not _re.search(r"paragraf[:\s]|pasus", raw, _re.I) and not (_cols and _rows):
            return None
        kind = "docx" if ("word" in t or "docx" in t or "dokument" in t) else ("xlsx" if ("excel" in t or "xlsx" in t or "tabel" in t) else "docx")  # DOC_KIND_V1
        title = (_qm.group(1).strip() if _qm else "GAMA dokument")
        _tbl = None
        if _cols and _rows and kind == "xlsx":
            _cl = [x.strip() for x in _re.split(r"[,;/]", _cols.group(1)) if x.strip()]
            _rw = []
            for _grp in _re.split(r"[,;]", _rows.group(1)):
                _p = [x.strip() for x in _re.split(r"[/|:]", _grp) if x.strip()]
                if _p: _rw.append(_p)
            if _cl and _rw: _tbl = {"cols": _cl, "rows": _rw}
        mp = _re.search(r"(?:paragraf|pasus(?:a|i)?)[:\s]+([^\n]+)", raw, _re.I)
        paras = [mp.group(1).strip()] if mp else ["Dokument kreiran kroz GAMA vodju."]
        r = make_doc(kind=kind, title=title, paras=paras, table=_tbl)
        if r.get("ok"):
            _dp = r.get("path")
            return {"ok": True, "say": "Dokument napravljen: %s\n%s" % (_dp, r.get("file_marker", "")),
                    "steps": 1, "fastpath": "doc", "file": _dp, "files": [_dp],
                    "trajectory": [{"tool": "make_doc", "args": {"kind": kind, "title": title},
                                    "ok": True, "file": _dp}]}
    except Exception as e:
        log("try_fast_doc greska: %s" % str(e)[:120])
    return None


