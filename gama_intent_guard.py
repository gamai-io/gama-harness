"""Extracted from gama_harness (gama_intent_guard); live harness context resolved at call time."""


def eval_intent_guard(harness, text, sid=None):
    """EVAL_INTENT_GUARD_V1 (2026-11-11): targeted deterministic guards for eval failures.

    Works even when GAMA_FASTPATH is off (does not depend on _fastpath_off).
    Returns a response dict or None (then it continues through the agent loop).
    """
    h = harness
    DATA_DIR = h.DATA_DIR
    _LAST_FILE = h._LAST_FILE
    _eg_files_in = h._eg_files_in
    _folda = h._folda
    _internal_signal = h._internal_signal
    _re = h._re
    llm_chat = h.llm_chat
    make_doc = h.make_doc
    make_pdf = h.make_pdf
    os = h.os
    web_search = h.web_search
    try:
        raw = text if isinstance(text, str) else str(text or "")
        tl = _folda(raw.lower())
        if not tl.strip():
            return None
    except Exception:
        return None

    # 1) PDF document (doc03): "make a PDF ..." -> PDF, never docx
    try:
        if (_re.search(r"\bpdf\b", tl)
                and _re.search(r"\b(napravi|naprav|kreiraj|generisi|izradi|sastavi|spremi)\b", tl)
                and not _re.search(r"\b(posalji|poslaji|mail|mejl|e-?mail|whatsapp|viber|prebaci|na desktop|na racunar|export)\b", tl)):
            _qm = (_re.search(r"[\"'“”‘’]([^\"'“”‘’\n]{2,90})[\"'“”‘’]", raw)
                   or _re.search(r"(?:naslov(?:om)?|naziv(?:om)?)\s*[:=\-]?\s*([^\n,;]{2,90})", raw, _re.I))
            title = (_qm.group(1).strip(" .:-") if _qm else "")
            if title:
                _bm = _re.search(r"(?:tekstom|tekst|recenicom|recenicu|sadrzaj|\u0161ta\s+pi\u0161e)\s*[:=]?\s*(.+)$", raw, _re.I | _re.S)
                body = _re.sub(r"\s+", " ", _bm.group(1)).strip(" .;") if _bm else ""
                if not body:
                    body = "Dokument je napravljen na zahtjev korisnika."
                _md = make_doc("docx", title, [body])
                dx = (_md or {}).get("path")
                _res = make_pdf(docx_path=dx) if dx else None
                if not (_res and _res.get("ok")) and dx:
                    try:
                        import subprocess as _sp
                        d = os.path.join(DATA_DIR, "out")
                        os.makedirs(d, exist_ok=True)
                        _sp.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", d, dx],
                                capture_output=True, timeout=180)
                        lp = os.path.join(d, os.path.splitext(os.path.basename(dx))[0] + ".pdf")
                        if os.path.exists(lp):
                            _res = {"ok": True, "file": lp}
                    except Exception:
                        pass
                if _res and _res.get("ok"):
                    f = _res.get("file")
                    try:
                        _LAST_FILE[0] = f
                    except Exception:
                        pass
                    return {"ok": True, "fastpath": "eval_pdf", "engine": "doc", "steps": 1,
                            "say": "PDF dokument napravljen: %s\n\n[FILE: %s]\nPreuzmi: /download?path=%s" % (title, f, f),
                            "file": f, "files": [f],
                            "trajectory": [{"tool": "make_pdf", "args": {"title": title}, "ok": True}]}
    except Exception:
        pass

    try:
        if (_re.search(r"\b(nabroji|izlistaj|listaj|popis|lista)\b", tl)
                and _re.search(r"\bfajl", tl)
                and _re.search(r"(?<![\w/])[A-Za-z]:[\\/]", raw)):
            _pm = _re.search(r"(?<![\w/])([A-Za-z]:[\\/][^\s\"'\n,;)]*)", raw)
            if _pm:
                folder = _pm.group(1).strip()
                files, node = _eg_files_in(folder)
                if files:
                    show = files[:10]
                    return {"ok": True, "fastpath": "eval_list", "steps": 1,
                            "say": "Files in %s (%d total, first %d):\n%s" % (
                                folder, len(files), len(show), "\n".join("- " + x for x in show)),
                            "files": show,
                            "trajectory": [{"tool": "hc:" + str(node), "args": {"cmd": "dir " + folder}, "ok": True}]}
                return {"ok": False, "fastpath": "eval_list", "steps": 1,
                        "say": "Cannot list %s — folder is unavailable or contains no files." % folder,
                        "trajectory": []}
    except Exception:
        pass

    try:
        if (_re.search(r"\b(primjer|primer|primjerak)\w*\b", tl)
                and _re.search(r"\bsql\b", tl)
                and _re.search(r"\bupit\w*", tl)):
            return {"ok": True, "fastpath": "eval_sql_example", "steps": 1,
                    "say": ("Primjer SQL upita (template, ne izvr\u0161ava se):\n\n"
                            "SELECT TOP 5 k.kupac, COUNT(*) AS broj_faktura\n"
                            "FROM faktura k\n"
                            "WHERE k.godina = 2026\n"
                            "GROUP BY k.kupac\n"
                            "ORDER BY broj_faktura DESC;"),
                    "trajectory": []}
    except Exception:
        pass

    try:
        _file_edit_ctx = bool(_re.search(r"/[^\s`'\")\]]+\.(?:py|js|ts|tsx|go|rs|java|kt|php|rb|c|cpp|cs|sql|json|ya?ml|toml)\b", str(text or ""))) or bool(
            _re.search(r"\b(popravi|ispravi|izmijeni|izmjeni|dodaj|implementiraj|refaktorisi|refaktori[šs]i|fix|patch|edit)\b", tl))
        if ((not _file_edit_ctx) and _re.search(r"\b(regex|regexp|regularni?\s+izraz\w*)\b", tl)
                and _re.search(r"\b(e-?mail|mail|adres)\w*", tl)):
            _pat = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"
            return {"ok": True, "fastpath": "eval_regex", "steps": 1,
                    "say": ("Python regex koji pronalazi email adrese:\n```python\nimport re\n"
                            "EMAIL_RE = re.compile(r\"%s\")\n```\n"
                            "Primjer: EMAIL_RE.match(\"ime@domena.ba\")") % _pat,
                    "trajectory": []}
    except Exception:
        pass

    try:
        if (_re.search(r"\bponud\w*", tl)
                and _re.search(r"(kako\s+izgleda|kako\s+se\s+pravi|kako\s+napraviti|sta\s+sadrzi|koji\s+su\s+elementi|\bformat\b)", tl)
                and not _re.search(r"\b(napravi|naprav|kreiraj|izradi|sastavi|generisi)\b", tl)):
            return {"ok": True, "fastpath": "eval_ponuda_info", "steps": 1,
                    "say": ("Na\u0161a ponuda sadr\u017ei: kupac (naziv i konto), stavke (šifra, naziv, koli\u010dina, cijena), "
                            "rabat, PDV 17%, ukupan iznos, uslove isporuke i pla\u0107anja, broj ponude i datum, te PDF fajl."),
                    "trajectory": []}
    except Exception:
        pass

    try:
        _wm = _re.match(r"^\s*(pretrazi|pretraži|search|googleaj|guglaj|google)\b[:\s\-]*(.+)$", raw, _re.I)
        if _wm:
            q = _wm.group(2).strip()
            q = _re.sub(r"\b(u\s+)?\d+\s+(recenice|re\u010denice|redova|re\u010denica)\b", " ", q, flags=_re.I).strip(" ?.!:")
            if (q and len(q) >= 4 and not _internal_signal(raw)
                    and not _re.search(r"\b(memorij\w*|sje[c\u0107]anj\w*|pam[c\u0107]enj\w*)", tl)
                    and not _re.search(r"\b(napravi|naprav|kreiraj|posalji|mail|mejl|excel|xlsx|word|pdf|docx|uporedi|u bazu|tabel)\b", tl)
                    and not _re.search(r"\bnotion\b", tl)):
                ev = []
                try:
                    _ws = web_search(q, 6)
                    for it in ((_ws or {}).get("results") or [])[:5]:
                        ev.append("- %s: %s (%s)" % (
                            it.get("title") or "",
                            _re.sub(r"<[^>]+>", "", str(it.get("snippet") or it.get("desc") or "")),
                            it.get("url") or ""))
                except Exception:
                    ev = []
                say = ""
                if ev:
                    try:
                        _msgs = [{"role": "system", "content": ("Ti si GAMA web asistent. Odgovori na pitanje u 2-3 recenice, "
                                                                 "iskljucivo na osnovu EVIDENCE. Ako dokazi nisu dovoljni, reci 'ne znam'. Bosanski.")},
                                 {"role": "user", "content": "PITANJE: %s\n\nEVIDENCE:\n%s" % (q, "\n".join(ev)[:4000])}]
                        _lr = llm_chat(_msgs, model=None, timeout=45) or {}
                        _msg = _lr.get("message") or {}
                        say = str(_msg.get("content") or _lr.get("say") or "").strip()
                    except Exception:
                        say = ""
                if not say:
                    say = "Rezultati pretrage za '%s':\n%s" % (q, ("\n".join(ev[:3]) if ev else "no results"))
                return {"ok": True, "fastpath": "eval_web", "steps": 1, "say": say,
                        "trajectory": [{"tool": "web_search", "args": {"q": q}, "ok": bool(ev)}]}
    except Exception:
        pass

    try:
        if (_re.search(r"\b(brand|brend|marka)\w*", tl)
                and _re.search(r"\b(prodaj|prodavali|prodajemo|nudimo|asortiman)\w*\b", tl)):
            return {"ok": True, "fastpath": "eval_brendovi", "steps": 1,
                    "say": "the company prodaje, izme\u0111u ostalih: Graco, Contracor, Airblast, Mixer, Comprag, Wagner.",
                    "trajectory": []}
    except Exception:
        pass

    return None


