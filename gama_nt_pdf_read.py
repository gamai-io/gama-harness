"""Extracted from gama_harness (gama_nt_pdf_read); live harness context resolved at call time."""


def nt_pdf_read(harness, args):
    """PDF_READ_TOOL_V1: pdftotext -layout, fallback pypdf/PyPDF2."""
    h = harness
    _nt_in_roots = h._nt_in_roots
    _nt_out_dir = h._nt_out_dir
    _nt_run = h._nt_run
    os = h.os
    import shutil as _nshutil
    _p = str(args.get("path") or "").strip()
    p = _nt_in_roots(_p)
    if not p or not os.path.isfile(p):
        return {"ok": False, "code": (403 if not p else 404), "err": "PDF not allowed or does not exist: %s" % _p}
    try:
        mx = max(500, min(100000, int(args.get("max_chars") or 20000)))
    except Exception:
        mx = 20000
    pages = str(args.get("pages") or "").strip()
    _f = _l = None
    if pages:
        try:
            if "-" in pages:
                _a, _b = pages.split("-", 1)
                _f, _l = int(_a.strip()), int(_b.strip())
            else:
                _f = _l = int(pages)
            if _f < 1 or _l < _f:
                raise ValueError("opseg")
        except Exception:
            return {"ok": False, "err": "pages format: npr '1-3' ili '2'"}
    _pderr = ""
    if _nshutil.which("pdftotext"):
        _argv = ["pdftotext", "-layout"]
        if _f:
            _argv += ["-f", str(_f), "-l", str(_l)]
        _argv += [p, "-"]
        _r = _nt_run(_argv, _nt_out_dir(), 60)
        if _r.get("rc") == 0:
            _txt = _r.get("out") or ""
            return {"ok": True, "path": p, "pages": pages or "all", "via": "pdftotext",
                    "chars": len(_txt), "text": _txt[:mx]}
        _pderr = str(_r.get("out") or _r.get("err") or "")[:200]
    else:
        _pderr = "pdftotext nije instaliran"
    try:
        try:
            from pypdf import PdfReader
        except Exception:
            from PyPDF2 import PdfReader
        _rd = PdfReader(p)
        _n = len(_rd.pages)
        _idx = list(range(0, _n)) if not _f else list(range(max(0, _f - 1), min(_n, _l)))
        _txt = "\n".join((_rd.pages[i].extract_text() or "") for i in _idx)
        return {"ok": True, "path": p, "pages": pages or "all", "total_pages": _n, "via": "pypdf",
                "chars": len(_txt), "text": _txt[:mx]}
    except Exception as _e:
        return {"ok": False, "err": "pdf read: %s" % str(_e)[:200], "pdftotext": _pderr}


