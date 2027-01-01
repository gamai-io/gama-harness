"""Extracted from gama_harness (gama_media_attach_block); live harness context resolved at call time."""


def media_attach_block(harness, text, sid, files):
    """MEDIA_ATTACH_V2: obradi priloge (slika/audio/pdf/xlsx/docx) i dodaj hint u prompt.
    Nikad tiho ne odbacuje: nepodrzani tipovi se eksplicitno navode."""
    h = harness
    _describe_image_file = h._describe_image_file
    _media_resolve = h._media_resolve
    _nt_xlsx_read = h._nt_xlsx_read
    log = h.log
    ocr_pdf_router = h.ocr_pdf_router
    os = h.os
    try:
        _files = [str(x) for x in (files or []) if str(x).strip()]
        if not _files:
            return text
        import mimetypes
        _notes = []
        _paths = []
        for _f in _files[:8]:
            _fp = _media_resolve(sid, _f)
            if not _fp:
                _notes.append("Prilog %s nije nadjen u uploads/%s." % (os.path.basename(_f), str(sid)[:20]))
                continue
            _paths.append(_fp)
            _bn = os.path.basename(_fp)
            _ext = os.path.splitext(_bn)[1].lower()
            _mime = mimetypes.guess_type(_fp)[0] or ""
            try:
                if _mime.startswith("image/") or _ext in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"):
                    _d, _via = _describe_image_file(_fp, "Opiši detaljno šta vidiš na slici, na bosanskom.")
                    if _d:
                        _notes.append("Slika %s (%s): %s" % (_bn, _via or "vision", _d[:900]))
                    else:
                        _notes.append("Slika %s: vizuelni opis nije uspio (probaj alat vision sa tom putanjom)." % _bn)
                elif _mime.startswith("audio/") or _ext in (".mp3", ".wav", ".m4a", ".ogg", ".flac"):
                    import gama_multimedia as _GM
                    _t = _GM.transcribe(_fp)
                    if _t and not str(_t).startswith("["):
                        _notes.append("Audio %s (transkript): %s" % (_bn, str(_t)[:1200]))
                    else:
                        _notes.append("Audio %s: transkripcija nije uspjela (%s)." % (_bn, str(_t)[:80]))
                elif _ext == ".pdf":
                    try:
                        _pt = ocr_pdf_router(_fp, "bos+eng", 6, 3) if "_pdf" == "" else None
                    except Exception:
                        _pt = None
                    _txt = ""
                    try:
                        import subprocess as _sp
                        _pr = _sp.run(["pdftotext", "-layout", _fp, "-"], capture_output=True, text=True, timeout=30)
                        _txt = (_pr.stdout or "").strip()
                    except Exception:
                        _txt = ""
                    _notes.append("PDF %s: %s" % (_bn, ("tekst: " + _txt[:1500]) if _txt else "nema izvlacivog teksta (skeniran? koristi ocr_pdf)"))
                elif _ext in (".xlsx", ".xlsm", ".csv"):
                    try:
                        _xr = _nt_xlsx_read({"path": _fp, "max_rows": 40})  # XLSX_READ_FN_V1
                        _notes.append("Tabela %s: %s" % (_bn, str(_xr.get("text") or _xr.get("say") or _xr)[:1200]))
                    except Exception as _xe:
                        _notes.append("Tabela %s: ne mogu procitati (%s)." % (_bn, str(_xe)[:80]))
                elif _ext == ".docx":
                    try:
                        from docx import Document as _Docx
                        _doc = _Docx(_fp)
                        _dt = "\n".join(p.text for p in _doc.paragraphs if p.text.strip())
                        _notes.append("DOCX %s: %s" % (_bn, (_dt[:1500] or "(prazan dokument)")))
                    except Exception:
                        _notes.append("DOCX %s: citac nije dostupan (python-docx)." % _bn)
                elif _ext in (".txt", ".md", ".json", ".csv", ".log", ".py", ".js", ".ts", ".tsx", ".jsx",
                              ".sql", ".html", ".css", ".yaml", ".yml", ".xml"):
                    try:
                        with open(_fp, "r", encoding="utf-8", errors="replace") as _tf:
                            _tt = _tf.read(8000)
                        _notes.append("Fajl %s (%d bajtova):\n%s" % (_bn, os.path.getsize(_fp), _tt[:6000]))
                    except Exception as _te:
                        _notes.append("Fajl %s: ne mogu procitati (%s)." % (_bn, str(_te)[:80]))
                else:
                    _notes.append("Prilog %s (%s) nije obradjen — tip nije podrzan za automatsku analizu; putanja je data." % (_bn, _ext or _mime or "?"))
            except Exception as _fe:
                _notes.append("Prilog %s: greska pri obradi (%s)." % (_bn, str(_fe)[:80]))
        if _paths:
            _notes.append("Putanje priloga: " + ", ".join(_paths))
        if _notes:
            text = (str(text or "") + "\n\n[PRILOZI]\n" + "\n".join("- " + n for n in _notes)).strip()
            try:
                log("MEDIA_ATTACH_V2: %d priloga, %d nota" % (len(_paths), len(_notes)))
            except Exception:
                pass
        return text
    except Exception:
        return text


