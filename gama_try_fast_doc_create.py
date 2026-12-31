"""Extracted from gama_harness (gama_try_fast_doc_create); live harness context resolved at call time."""


def try_fast_doc_create(harness, text):
    """DOC_CREATE_FAST_V1 (2026-11-27): "make a PDF report about <topic>" -> 1 LLM + make_doc/make_pdf.

    Before: agent loop 20-40 s, sometimes a false refusal ("I can't make a PDF ... the given data contains").
    Now: deterministic, with verification of the file on disk. Does not touch tasks with a database/offer/mail.
    """
    h = harness
    _re = h._re
    _sane_model = h._sane_model
    exec_tool = h.exec_tool
    llm_chat = h.llm_chat
    log = h.log
    os = h.os
    try:
        t = str(text or "").strip()
        if not (10 <= len(t) <= 200):
            return None
        if _re.search(r"(?i)(sql|baza|kupc|cijen|zalih|ponud|faktur|mail|mejl|email|posalji|po\u0161alji|"
                      r"tabel|excel|xlsx|na osnovu|iz fajla|dodaj|ubaci u)", t):
            return None
        m = _re.search(r"(?i)^\s*(?:napravi|napisi|napi\u0161i|sastavi|pripremi|generisi|generi\u0161i)\s+"
                       r"(?:mi\s+)?(?:kratak\s+|kratki\s+|detaljan\s+|detaljni\s+)?"
                       r"(pdf|docx|word|dokument|izvje[s\u0161]taj|izvestaj|report)\s*"
                       r"(?:izvje[s\u0161]taj|izvestaj|report|dokument|fajl|file)?\s*"
                       r"(?:o|na temu|za)\s+(.{3,120})$", t)
        if not m:
            return None
        _kind_w = (m.group(1) or "").lower()
        _topic = m.group(2).strip().rstrip(".")
        _want_pdf = _kind_w in ("pdf", "dokument", "izvjestaj", "izvještaj", "izveštaj", "izvestaj", "report")
        _r = llm_chat([
            {"role": "system", "content": "Ti si pisac izvjestaja. Napisi sadrzajan izvjestaj na bosanskom "
                                          "(ijekavica) o zadatoj temi: kratak uvod, 5-7 paragrafa sa "
                                          "podnaslovima i 3-5 prakticnih preporuka. Bez izmisljanja brojeva "
                                          "i bez spominjanja alata. Vrati samo tekst izvjestaja."},
            {"role": "user", "content": "Tema: %s" % _topic}],
            tools=None, timeout=60, temperature=0.4,
            model=_sane_model(os.environ.get("GAMA_DOC_MODEL") or "deepseek/deepseek-flash"))
        _body = str(((_r or {}).get("message") or {}).get("content") or "").strip()
        if len(_body) < 80:
            return None
        _paras = [x.strip() for x in _re.split(r"\n{2,}", _body) if x.strip()][:12]
        _title = _topic[:80].strip()
        if _title and _title[0].islower():
            _title = _title[0].upper() + _title[1:]
        _d = exec_tool("make_doc", {"kind": "docx", "title": _title, "paras": _paras})
        _path = ""
        try:
            _path = str(((_d or {}).get("path") or (_d or {}).get("file") or (_d or {}).get("out") or ""))
        except Exception:
            _path = ""
        if not _path or not os.path.isfile(_path):
            return None
        _pdf = ""
        if _want_pdf:
            _pp = exec_tool("make_pdf", {"docx": _path})
            try:
                _pdf = str(((_pp or {}).get("path") or (_pp or {}).get("file") or ""))
            except Exception:
                _pdf = ""
        _final = _pdf if (_pdf and os.path.isfile(_pdf)) else _path
        _sz = os.path.getsize(_final)
        log("DOC_CREATE_FAST_V1: %s (%d B) pdf=%s" % (_final, _sz, bool(_pdf)))
        return {"ok": True, "engine": "doc", "fastpath": "doc_create", "steps": 2, "verified": True,
                "say": ("Dokument je napravljen i provjeren na disku.\n\n- **Fajl:** `%s` (%d B)\n"
                        "- **Naslov:** %s\n- **Paragrafa:** %d%s"
                        % (_final, _sz, _title, len(_paras),
                           ("\n- **DOCX:** `%s`" % _path) if (_pdf and _pdf != _path) else "")),
                "trajectory": [{"tool": "make_doc", "args": {"title": _title}, "ok": True}]
                               + ([{"tool": "make_pdf", "args": {"docx": _path}, "ok": True}] if _pdf else [])}
    except Exception as _dce:
        log("DOC_CREATE_FAST_V1 greska: %s" % str(_dce)[:140])
    return None


