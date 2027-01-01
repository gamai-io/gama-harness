"""Extracted from gama_harness (gama_try_fast_pdf); live harness context resolved at call time."""


def try_fast_pdf(harness, text):
    """PDF_FP_V1 (V8): 'make a PDF report <title> with a table and paragraphs' -> deterministic PDF.
    Prevent 'tabel'/'prodaj' from hijacking the task to SQL (30-step flailing) and 140s opencode fallback.
    If the topic is sales/turnover -> table with REAL data from appdb; otherwise a generic table."""
    h = harness
    DATA_DIR = h.DATA_DIR
    _LAST_FILE = h._LAST_FILE
    _PDF_MJESECI = h._PDF_MJESECI
    _fastcheck = h._fastcheck
    _fastpath_off = h._fastpath_off
    _pdf_num = h._pdf_num
    _re = h._re
    _sql_rows = h._sql_rows
    log = h.log
    make_doc = h.make_doc
    make_pdf = h.make_pdf
    os = h.os
    if _fastpath_off():
        return None
    try:
        raw = str(text or "")
        t = _fastcheck(raw).lower()
        # 1) dokument-zahtjev za PDF/izvjestaj (+ tabel/paragraf)
        if not (_re.search(r"\b(napravi|naprav|kreiraj|generisi|generisi|izradi|sastavi|spremi|sacuvaj)\b", t)
                and _re.search(r"\bpdf\b", t)
                and ("tabel" in t or "paragraf" in t or "izvjest" in t or "izvjest" in t)):
            return None
        if _re.search(r"\b(posalji|posaljite|mail|mejl|na wa\b|whatsapp|viber|prebaci|na desktop|na racunar|na workstation|na nodeb|na kucu|export)\b", t):
            return None
        if _re.search(r"\b\d{4,}\b", raw) or _re.search(r"\b[A-Z]{2,}\d{2,}\b", raw):
            return None
        # 3) naslov
        title = ""
        m = _re.search(r"naslov\s+([^\n]{1,60}?)(?:\s+sa\b|\s+s\s|\s+i\b|[,.]|$)", raw, _re.I)
        if m:
            title = m.group(1).strip(" .:-")
        if not title:
            m2 = _re.search(r"\b(?:o|za|od)\s+([^\n]{2,40}?)(?:\s+sa\b|[,.]|$)", raw, _re.I)
            title = ("Izvještaj o " + m2.group(1).strip(" .:-")) if m2 else "Izvještaj"
        if len(title) < 2:
            title = "Izvještaj"
        sales = any(k in t for k in ("prodaj", "promet", "faktur", "kupac", "kupc"))
        _body = ""
        _bm = _re.search(r"(?:sa\s+)?(?:tekstom|tekst|sadrzaj|sadržaj)\s*[:=]?\s*(.+)$", raw, _re.I | _re.S)
        if _bm:
            _body = _re.sub(r"\s+", " ", _bm.group(1)).strip(" .;")
        paras = ["Predmet: %s." % title]
        if _body:
            paras.append(_body)
        else:
            paras.append("Izvještaj generisan automatski iz poslovnog sistema.")
        if sales:
            rows = []
            try:
                rows = _sql_rows("SELECT MONTH(k.datfakt) mj, COUNT(DISTINCT k.brkalk) faktura,"
                                 "CAST(SUM(s.kol*s.fakcij) AS numeric(18,2)) neto "
                                 "FROM kalk k JOIN kustavke s ON s.brkalk=k.brkalk "
                                 "WHERE YEAR(k.datfakt)=YEAR(GETDATE()) "
                                 "GROUP BY MONTH(k.datfakt) ORDER BY mj")
            except Exception:
                rows = []
            if rows:
                paras.append("")
                paras.append("Pregled po mjesecima")
                paras.append("Mjesec | Fakture | Neto (KM)")
                tf = 0
                tn = 0.0
                for r in rows:
                    try:
                        mj = int(r[0]); f = int(r[1]); n = float(r[2])
                    except Exception:
                        continue
                    tf += f; tn += n
                    paras.append("%s | %d | %s" % (_PDF_MJESECI.get(mj, str(mj)), f, _pdf_num(n)))
                paras.append("UKUPNO | %d | %s" % (tf, _pdf_num(tn)))
                paras.append("")
                paras.append("Zaključak")
                paras.append("U posmatranom periodu ostvareno je ukupno %s KM neto kroz %d faktura." % (_pdf_num(tn), tf))
        else:
            paras.append("")
            # PDF_NO_PLACEHOLDER_V1 (2026-10-21, T2_sys M12): NIKAD izmisljeni redovi tipa "Prva stavka 100".
            paras.append("Napomena: za ovu temu nema brojcanih podataka u sistemu — izvjestaj je tekstualni.")
            paras.append("")
            paras.append("Ovaj izvještaj je generisan automatski.")
        _md = make_doc("docx", title, paras)
        if not (_md and _md.get("ok")):
            return None
        dx = _md.get("path")
        _res = make_pdf(docx_path=dx)
        if not (_res and _res.get("ok")):
            try:
                import subprocess as _sp
                d = os.path.join(DATA_DIR, "out"); os.makedirs(d, exist_ok=True)
                _sp.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", d, dx],
                        capture_output=True, timeout=180)
                _lp = os.path.join(d, os.path.splitext(os.path.basename(dx))[0] + ".pdf")
                if os.path.exists(_lp):
                    _res = {"ok": True, "file": _lp, "bytes": os.path.getsize(_lp)}
            except Exception:
                pass
        if not (_res and _res.get("ok")):
            return None
        f = _res.get("file")
        _LAST_FILE[0] = f
        return {"ok": True, "fastpath": "pdf", "engine": "doc", "steps": 1,
                "say": "PDF report created: %s\n\n[FILE: %s]\nDownload: /download?path=%s" % (title, f, f),
                "trajectory": [{"tool": "make_pdf", "args": {"title": title, "tabela": sales}, "ok": True}]}
    except Exception as _pe:
        log("try_fast_pdf greska: %s" % str(_pe)[:140])
        return None


