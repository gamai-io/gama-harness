"""Extracted from gama_harness (gama_nt6_pdf); live harness context resolved at call time."""


def nt6_pdf_forms(harness, args):
    """NATIVE_TOOLS_6_V1: AcroForm list/fill/flatten (pdftk fill+flatten, pypdf fallback)."""
    h = harness
    _nt5_out_path = h._nt5_out_path
    _nt6_pdf_str = h._nt6_pdf_str
    _nt6_shutil = h._nt6_shutil
    _nt_in_roots = h._nt_in_roots
    _nt_run = h._nt_run
    os = h.os
    time = h.time
    _act = str(args.get("action") or "list").strip().lower()
    if _act not in ("list", "fill", "flatten"):
        return {"ok": False, "err": "action must be list|fill|flatten"}
    _in = _nt_in_roots(args.get("path") or "")
    if not _in or not os.path.isfile(_in):
        return {"ok": False, "code": 403, "err": "path is not allowed or does not exist"}
    try:
        from pypdf import PdfReader, PdfWriter
    except Exception as _e:
        return {"ok": False, "err": "pypdf is not installed: %s" % str(_e)[:120]}
    try:
        _r = PdfReader(_in)
    except Exception as _e:
        return {"ok": False, "err": "pdf_forms: %s" % str(_e)[:200]}
    try:
        _flds = _r.get_fields() or {}
    except Exception:
        _flds = {}
    _names = sorted([str(_k) for _k in _flds.keys()])
    if _act == "list":
        _fields = []
        for _n, _d in _flds.items():
            _v = _d.get("/V") if hasattr(_d, "get") else None
            if isinstance(_v, bytes):
                try:
                    _v = _v.decode("utf-8", "replace")
                except Exception:
                    _v = str(_v)
            elif _v is not None and not isinstance(_v, str):
                _v = str(_v)
            _ft = _d.get("/FT") if hasattr(_d, "get") else ""
            _fields.append({"name": str(_n), "type": str(_ft or ""), "value": _v})
        return {"ok": True, "path": _in, "pages": len(_r.pages), "count": len(_fields), "fields": _fields}
    _vals = args.get("values") or {}
    if not isinstance(_vals, dict):
        return {"ok": False, "err": "values must be an object {ime: vrijednost}"}
    _vals = {str(_k): ("" if _v is None else str(_v)) for _k, _v in _vals.items()}
    if _act == "fill" and not _vals:
        return {"ok": False, "err": "values je obavezan za fill"}
    _outp = _nt5_out_path(args.get("out"), "form_%s.pdf" % time.strftime("%Y%m%d_%H%M%S"), ".pdf")
    if not _outp:
        return {"ok": False, "code": 403, "err": "out is not in allowed roots"}
    if os.path.realpath(_outp) == os.path.realpath(_in):
        return {"ok": False, "err": "out ne smije biti isti kao original"}
    _do_flat = bool(args.get("flatten")) or _act == "flatten"
    _apply = {_k: _v for _k, _v in _vals.items() if _k in _names}
    _unknown = sorted([_k for _k in _vals if _k not in _names])
    _tk = _nt6_shutil.which("pdftk")
    if _tk and (_apply or _do_flat):
        _fdf = "/tmp/fdf_%d.fdf" % int(time.time() * 1000)
        _q = {}
        try:
            _lines = ["%FDF-1.2", "1 0 obj", "<< /FDF << /Fields ["]
            for _k, _v in _apply.items():
                _lines.append("<< /T %s /V %s >>" % (_nt6_pdf_str(_k), _nt6_pdf_str(_v)))
            _lines += ["] >> >>", "endobj", "trailer", "<< ~ 1 0 R >>", "%%EOF"]
            with open(_fdf, "w", encoding="ascii") as _f:
                _f.write("\n".join(_lines) + "\n")
            _argv = [_tk, _in, "fill_form", _fdf, "output", _outp]
            if _do_flat:
                _argv.append("flatten")
            _q = _nt_run(_argv, cwd="/tmp", timeout=120)
        except Exception as _e:
            return {"ok": False, "err": "pdf_forms pdftk: %s" % str(_e)[:200]}
        finally:
            try:
                if os.path.isfile(_fdf):
                    os.unlink(_fdf)
            except Exception:
                pass
        if not os.path.isfile(_outp):
            return {"ok": False, "err": "pdftk did not produce output",
                    "detail": str(_q.get("out") or "")[-300:]}
        _flat = False
        _left = None
        try:
            _o = PdfReader(_outp)
            _left = len(_o.get_fields() or {})
            _wid = 0
            for _pg in _o.pages:
                try:
                    _wid += len(_pg.get("/Annots") or [])
                except Exception:
                    pass
            _flat = bool(_do_flat and _left == 0 and _wid == 0)
        except Exception:
            pass
        return {"ok": True, "path": _in, "out": _outp, "fields": _names[:80], "count": len(_names),
                "filled": len(_apply), "unknown": _unknown, "flattened": _flat,
                "via": "pdftk", "fields_left": _left}
    _stage = _outp
    if _do_flat:
        _stage = _nt_in_roots("/tmp/form_stage_%d.pdf" % int(time.time() * 1000), create=True) or _outp
    try:
        _w = PdfWriter(clone_from=_r)
        if hasattr(_w, "set_need_appearances_writer"):
            try:
                _w.set_need_appearances_writer(True)
            except Exception:
                pass
        for _pg in _w.pages:
            try:
                _w.update_page_form_field_values(_pg, _apply)
            except Exception:
                pass
        with open(_stage, "wb") as _f:
            _w.write(_f)
    except Exception as _e:
        return {"ok": False, "err": "pdf_forms fill: %s" % str(_e)[:200]}
    _flat = False
    if _do_flat:
        _q = _nt_run(["qpdf", "--warning-exit-0", "--flatten-annotations=all", _stage, _outp],
                     cwd="/tmp", timeout=90)
        _flat = (bool(_q.get("ok")) or str(_q.get("rc")) == "3") and os.path.isfile(_outp)
        try:
            if _stage != _outp and os.path.isfile(_stage):
                os.unlink(_stage)
        except Exception:
            pass
    return {"ok": True, "path": _in, "out": _outp, "fields": _names[:80], "count": len(_names),
            "filled": len(_apply), "unknown": _unknown, "flattened": _flat, "via": "pypdf"}


