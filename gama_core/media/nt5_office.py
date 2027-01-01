# -*- coding: utf-8 -*-
"""NATIVE_TOOLS_5 office helpers (pptx_create / docx_template), extracted from gama_harness.

Pure-ish module with dependency injection: out path resolution, allowed-root check,
sha256 hashing and (optional) cache clearing are passed in by the caller.
No harness imports.
"""
import os
import time


def pptx_create(args, out_path_fn, in_roots_fn, sha_fn):
    """NATIVE_TOOLS_5_V1: pravi .pptx (naslovni slide + slide po sekciji; opciona slika na prvom)."""
    _title = str(args.get("title") or "").strip() or "Prezentacija"
    _secs = args.get("sections") or []
    if isinstance(_secs, dict):
        _secs = [{"h": _k, "bullets": _v} for _k, _v in _secs.items()]
    if not isinstance(_secs, list) or not _secs:
        return {"ok": False, "err": "sections (list) is required"}
    _out = out_path_fn(args.get("out"), "pptx_%s.pptx" % time.strftime("%Y%m%d_%H%M%S"), ".pptx")
    if not _out:
        return {"ok": False, "code": 403, "err": "out is not in allowed roots"}
    try:
        from pptx import Presentation as _Prs
        from pptx.util import Inches as _In
    except Exception as _e:
        return {"ok": False, "err": "python-pptx is not installed: %s" % str(_e)[:120]}
    _img_note = ""
    try:
        _prs = _Prs()
        _s0 = _prs.slides.add_slide(_prs.slide_layouts[0])
        try:
            _s0.shapes.title.text = _title
        except Exception:
            pass
        try:
            _s0.placeholders[1].text = str(args.get("subtitle") or time.strftime("%d.%m.%Y"))
        except Exception:
            pass
        _img = str(args.get("image") or "").strip()
        if _img:
            _ip = in_roots_fn(_img)
            if _ip and os.path.isfile(_ip):
                try:
                    _prs.slides[0].shapes.add_picture(_ip, _In(0.8), _In(1.9), width=_In(8.4))
                except Exception as _pe:
                    _img_note = "slika nije dodata: %s" % str(_pe)[:100]
            else:
                _img_note = "image not allowed or does not exist: %s" % _img[:120]
        for _s in _secs:
            _slide = _prs.slides.add_slide(_prs.slide_layouts[1])
            _h = str((_s or {}).get("h") or (_s if isinstance(_s, str) else "") or "Sekcija")
            try:
                _slide.shapes.title.text = _h[:150]
            except Exception:
                pass
            _bul = (_s or {}).get("bullets") if isinstance(_s, dict) else []
            if isinstance(_bul, str):
                _bul = [x.strip() for x in _bul.split("\n") if x.strip()]
            _bul = _bul or []
            try:
                _tf = _slide.placeholders[1].text_frame
                _tf.clear()
                for _i, _b in enumerate(_bul[:20]):
                    _p = _tf.paragraphs[0] if _i == 0 else _tf.add_paragraph()
                    _txt = str(_b).strip()
                    _lvl = 0
                    while _txt.startswith(("-", "•", "*")):
                        _txt = _txt[1:].strip()
                        _lvl = 1
                    _p.text = _txt[:300]
                    _p.level = _lvl
            except Exception:
                pass
        _prs.save(_out)
    except Exception as _e:
        return {"ok": False, "err": "pptx_create: %s" % str(_e)[:200]}
    return {"ok": True, "path": _out, "slides": len(_prs.slides), "sha256": sha_fn(_out),
            "note": _img_note, "url": "/download?path=%s" % _out, "file_marker": "[FILE: %s]" % _out}


def docx_template(args, out_path_fn, in_roots_fn, sha_fn, cache_clear_fn=None):
    """NATIVE_TOOLS_5_V1: .docx template -> new file; {{key}} replacement (run-level) + optional table."""
    _tpl = str(args.get("template") or args.get("path") or "").strip()
    _tp = in_roots_fn(_tpl)
    if not _tp or not os.path.isfile(_tp):
        return {"ok": False, "code": 403 if not _tp else 404,
                "err": "template does not exist or is not allowed: %s" % _tpl}
    if os.path.splitext(_tp)[1].lower() != ".docx":
        return {"ok": False, "err": "template must be .docx"}
    _vars = args.get("vars") or {}
    if not isinstance(_vars, dict):
        return {"ok": False, "err": "vars mora biti objekat {kljuc: vrijednost}"}
    _out = out_path_fn(args.get("out"), "docx_%s.docx" % time.strftime("%Y%m%d_%H%M%S"), ".docx")
    if not _out:
        return {"ok": False, "code": 403, "err": "out is not in allowed roots"}
    if os.path.realpath(_out) == os.path.realpath(_tp):
        return {"ok": False, "err": "out must be a new file (template is not modified)"}
    try:
        from docx import Document as _Doc
        _doc = _Doc(_tp)
    except Exception as _e:
        return {"ok": False, "err": "docx open: %s" % str(_e)[:160]}
    _cnt = [0]

    def _rep_par(_p):
        for _k, _v in _vars.items():
            _tok = "{{%s}}" % _k
            if _tok not in (_p.text or ""):
                continue
            _hit = False
            for _r in _p.runs:
                if _tok in (_r.text or ""):
                    _r.text = _r.text.replace(_tok, str(_v))
                    _hit = True
            if _tok in (_p.text or ""):
                _full = (_p.text or "").replace(_tok, str(_v))
                if _p.runs:
                    _p.runs[0].text = _full
                    for _r in _p.runs[1:]:
                        _r.text = ""
                else:
                    _p.add_run(_full)
                _hit = True
            if _hit:
                _cnt[0] += 1

    try:
        for _p in _doc.paragraphs:
            _rep_par(_p)
        for _tbl in _doc.tables:
            for _row in _tbl.rows:
                for _cell in _row.cells:
                    for _p in _cell.paragraphs:
                        _rep_par(_p)
        for _sec in _doc.sections:
            for _hf in (_sec.header, _sec.footer):
                try:
                    for _p in _hf.paragraphs:
                        _rep_par(_p)
                    for _tbl in _hf.tables:
                        for _row in _tbl.rows:
                            for _cell in _row.cells:
                                for _p in _cell.paragraphs:
                                    _rep_par(_p)
                except Exception:
                    pass
        _tblspec = args.get("table") or None
        _added = 0
        if isinstance(_tblspec, dict):
            _cols = _tblspec.get("cols") or []
            _rows = _tblspec.get("rows") or []
            if isinstance(_cols, (list, tuple)) and _cols:
                _head = str(args.get("heading") or "").strip()
                if _head:
                    try:
                        _doc.add_paragraph(_head, style="Heading 1")
                    except Exception:
                        _doc.add_paragraph(_head)
                _t = _doc.add_table(rows=1, cols=len(_cols))
                try:
                    _t.style = "Table Grid"
                except Exception:
                    pass
                for _i, _c in enumerate(_cols):
                    _t.rows[0].cells[_i].text = str(_c)
                for _r in (_rows or []):
                    _cells = _t.add_row().cells
                    for _i, _v in enumerate(list(_r)[:len(_cols)]):
                        _cells[_i].text = "" if _v is None else str(_v)
                _added = 1
        _doc.save(_out)
    except Exception as _e:
        return {"ok": False, "err": "docx_template: %s" % str(_e)[:200]}
    try:
        if cache_clear_fn is not None:
            cache_clear_fn()
    except Exception:
        pass
    return {"ok": True, "path": _out, "replacements": _cnt[0], "tables_added": _added,
            "sha256": sha_fn(_out), "url": "/download?path=%s" % _out,
            "file_marker": "[FILE: %s]" % _out}
