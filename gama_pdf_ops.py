"""PDF ops (merge|split|rotate|info), extracted from gama_harness. Pure stdlib + lazy pypdf."""
import re


def pdf_reader(path):
    from pypdf import PdfReader
    return PdfReader(path)


def pdf_pages(spec, total):
    """'1-3,5' (1-based) -> list of 0-based indices; empty -> all."""
    _s = str(spec or "").strip()
    if not _s:
        return list(range(total))
    _idx = []
    for _part in re.split(r"[,\s]+", _s):
        if not _part:
            continue
        if "-" in _part:
            _a, _b = _part.split("-", 1)
            try:
                _a, _b = int(_a), int(_b)
            except Exception:
                continue
            for _p in range(max(1, _a), min(total, _b) + 1):
                _idx.append(_p - 1)
        else:
            try:
                _p = int(_part)
            except Exception:
                continue
            if 1 <= _p <= total:
                _idx.append(_p - 1)
    _seen = []
    for _i in _idx:
        if _i not in _seen:
            _seen.append(_i)
    return _seen


def pdf_ops(args, in_roots_fn, out_dir_fn, run_fn, time_mod=None, os_mod=None,
            reader_fn=None, pages_fn=None):
    """NATIVE_TOOLS_3_V1: merge|split|rotate|info (pypdf; fallback pdfunite/qpdf)."""
    import os as _os_real
    import time as _time_real
    os = os_mod if os_mod is not None else _os_real
    time = time_mod if time_mod is not None else _time_real
    _nt_in_roots = in_roots_fn
    _nt_out_dir = out_dir_fn
    _nt_run = run_fn
    _nt3_pdf_reader = reader_fn or pdf_reader
    _nt3_pdf_pages = pages_fn or pdf_pages
    _act = str(args.get("action") or "info").strip().lower()
    if _act not in ("merge", "split", "rotate", "info"):
        return {"ok": False, "err": "action must be merge|split|rotate|info"}
    _paths = args.get("paths") or args.get("path") or []
    if isinstance(_paths, str):
        _paths = [_paths]
    if not isinstance(_paths, list):
        _paths = []
    _real = []
    for _p in _paths:
        _r = _nt_in_roots(str(_p or ""))
        if not _r:
            return {"ok": False, "err": "path is not in allowed roots: %s" % str(_p)[:200]}
        if not os.path.isfile(_r):
            return {"ok": False, "err": "file does not exist: %s" % _r}
        _real.append(_r)
    if not _real:
        return {"ok": False, "err": "paths je obavezan"}
    _out_in = str(args.get("out") or "").strip()
    _out = _nt_in_roots(_out_in, create=True) if _out_in else ""
    if _out_in and not _out:
        return {"ok": False, "err": "out must be under workspace/out or /tmp"}
    try:
        if _act == "info":
            _res = []
            for _p in _real:
                try:
                    _rd = _nt3_pdf_reader(_p)
                    _meta = {}
                    try:
                        _meta = {str(k): str(v)[:200] for k, v in (dict(_rd.metadata or {})).items()}
                    except Exception:
                        _meta = {}
                    _res.append({"path": _p, "pages": len(_rd.pages), "bytes": os.path.getsize(_p),
                                 "encrypted": bool(getattr(_rd, "is_encrypted", False)), "meta": _meta})
                except Exception as _e:
                    _r = _nt_run(["pdfinfo", _p], _nt_out_dir(), 20)
                    _m = re.search(r"^Pages:\s+(\d+)", _r.get("out") or "", re.M)
                    _res.append({"path": _p, "pages": int(_m.group(1)) if _m else None,
                                 "bytes": os.path.getsize(_p), "via": "pdfinfo",
                                 "err": str(_e)[:160]})
            return {"ok": True, "files": _res, "count": len(_res),
                    "pages": [r.get("pages") for r in _res]}
        if _act == "merge":
            if len(_real) < 2:
                return {"ok": False, "err": "merge trazi najmanje 2 PDF-a"}
            _dst = _out or os.path.join(_nt_out_dir(), "merged-%d.pdf" % int(time.time()))
            _dst = os.path.splitext(_dst)[0] + ".pdf"
            try:
                from pypdf import PdfWriter
                _w = PdfWriter()
                for _p in _real:
                    _rd = _nt3_pdf_reader(_p)
                    for _pg in _rd.pages:
                        _w.add_page(_pg)
                with open(_dst, "wb") as _f:
                    _w.write(_f)
                _via = "pypdf"
            except Exception as _e1:
                _r = _nt_run(["pdfunite"] + _real + [_dst], _nt_out_dir(), 60)
                if not _r.get("ok"):
                    return {"ok": False, "err": "merge: %s | %s" % (str(_e1)[:120], _r.get("out") or _r.get("err"))}
                _via = "pdfunite"
            try:
                _n = len(_nt3_pdf_reader(_dst).pages)
            except Exception:
                _n = None
            return {"ok": True, "out": _dst, "pages": _n, "inputs": _real, "via": _via,
                    "bytes": os.path.getsize(_dst), "file_marker": "[FILE: %s]" % _dst}
        if _act == "split":
            _src = _real[0]
            if not _out_in:
                return {"ok": False, "err": "split trazi out (osnovno ime izlaza)"}
            _rd = _nt3_pdf_reader(_src)
            _idx = _nt3_pdf_pages(args.get("pages"), len(_rd.pages))
            if not _idx:
                return {"ok": False, "err": "no pages for split (pages=%s)" % args.get("pages")}
            _base, _ext = os.path.splitext(_out)
            _files = []
            from pypdf import PdfWriter
            for _i in _idx:
                _w = PdfWriter()
                _w.add_page(_rd.pages[_i])
                _fp = "%s_p%d%s" % (_base, _i + 1, _ext or ".pdf")
                with open(_fp, "wb") as _f:
                    _w.write(_f)
                _files.append(_fp)
            return {"ok": True, "out": _files, "count": len(_files), "source": _src, "via": "pypdf"}
        # rotate
        _src = _real[0]
        try:
            _deg = int(args.get("degrees") if args.get("degrees") is not None else 90)
        except Exception:
            _deg = 90
        _deg = ((_deg + 180) % 360) - 180
        if _deg % 90 != 0:
            return {"ok": False, "err": "degrees must be a multiple of 90"}
        _dst = _out or os.path.join(_nt_out_dir(), "rotated-%d.pdf" % int(time.time()))
        _dst = os.path.splitext(_dst)[0] + ".pdf"
        _rd = _nt3_pdf_reader(_src)
        _idx = _nt3_pdf_pages(args.get("pages"), len(_rd.pages))
        from pypdf import PdfWriter
        _w = PdfWriter()
        for _i, _pg in enumerate(_rd.pages):
            if _i in _idx:
                try:
                    _pg.rotate(_deg)
                except Exception:
                    pass
            _w.add_page(_pg)
        with open(_dst, "wb") as _f:
            _w.write(_f)
        return {"ok": True, "out": _dst, "degrees": _deg, "pages": len(_rd.pages),
                "rotated": len(_idx), "via": "pypdf", "bytes": os.path.getsize(_dst),
                "file_marker": "[FILE: %s]" % _dst}
    except Exception as _e:
        return {"ok": False, "err": "pdf_ops %s: %s" % (_act, str(_e)[:200])}
