"""Extracted from gama_harness (gama_ocr_pdf_router); live harness context resolved at call time."""


def ocr_pdf_router(harness, path, lang="bos+eng", psm=11, max_pages=5):
    """PDF -> pages -> OCR_ROUTER_V1 (OCR first, VLM where OCR is doubtful)."""
    h = harness
    _shrink_b64 = h._shrink_b64
    _vision_text = h._vision_text
    ocr_image = h.ocr_image
    os = h.os
    time = h.time
    vision_ask = h.vision_ask
    import subprocess as _sp
    import tempfile as _tf
    try:
        _mp = max(1, min(int(max_pages or 5), 30))
    except Exception:
        _mp = 5
    pages = []
    try:
        with _tf.TemporaryDirectory() as _td:
            _sp.run(["pdftoppm", "-r", "150", "-f", "1", "-l", str(_mp), "-png", str(path),
                     os.path.join(_td, "p")], timeout=180,
                    stdout=_sp.DEVNULL, stderr=_sp.DEVNULL)
            _files = sorted(f for f in os.listdir(_td) if f.endswith(".png"))
            for _i, _fn in enumerate(_files, 1):
                _img = os.path.join(_td, _fn)
                _t0 = time.time()
                _o = ocr_image(_img, lang, psm)
                _ocr_ms = int((time.time() - _t0) * 1000)
                _txt = str(_o.get("text") or "").strip()
                _via, _conf, _sus = "ocr", None, False
                try:
                    import gama_ocr_router as _OR
                    _q = _OR.quality(_img, lang=lang)
                    _conf, _sus = _q.get("conf"), bool(_q.get("suspicious"))
                except Exception:
                    _OR = None
                if _txt and _sus:
                    try:
                        import base64 as _b64
                        _raw = _b64.b64encode(open(_img, "rb").read()).decode()
                        _t1 = time.time()
                        _v = vision_ask("Prepiši sav vidljivi tekst sa slike, bez komentara.",
                                        _shrink_b64(_raw))
                        _vms = int((time.time() - _t1) * 1000)
                        _vt = _vision_text(_v)
                        if _v.get("ok") and _vt:
                            _txt, _via = _vt, "ocr_lowconf_vision"
                            try:
                                _OR.note("fallback", _ocr_ms, _vms, _conf)
                            except Exception:
                                pass
                    except Exception:
                        pass
                if _via == "ocr":
                    try:
                        import gama_ocr_router as _OR2
                        _OR2.note("ocr", _ocr_ms, 0, _conf)
                    except Exception:
                        pass
                if _txt:
                    pages.append({"page": _i, "via": _via, "conf": _conf, "text": _txt})
    except Exception as _e:
        return {"ok": False, "err": "pdf_router: %s" % str(_e)[:160]}
    if not pages:
        return {"ok": False, "err": "pdf_router: no text"}
    _all = "\n\n".join("[strana %d]\n%s" % (p["page"], p["text"]) for p in pages)
    return {"ok": True, "text": _all, "via": "pdf_router", "pages": pages,
            "page_count": len(pages),
            "say": "Tekst iz PDF-a (%d str.):\n%s" % (len(pages), _all[:3000])}


