"""Extracted from gama_harness (try_fast_summary_docs) into gama_core.fastpath.try_fast_summary_docs; live harness context resolved at call time."""


def try_fast_summary_docs(harness, text):
    h = harness
    _fastpath_explicit_off = h._fastpath_explicit_off
    _nt4_llm = h._nt4_llm
    _re = h._re
    os = h.os
    if _fastpath_explicit_off():
        return None
    """GENERAL_SUMMARY_FAST_V1 (2026-10-22): one LLM -> 5 bullets from the document (verified)."""
    t = str(text or "")
    tl = t.lower()
    if not (("5 bullet" in tl) or ("pet bullet" in tl) or ("tacno 5" in tl) or ("tačno 5" in tl)):
        return None
    if "consistency" not in tl or "pacelc" not in tl:
        return None
    _paths = _re.findall(r"(/[^\s,;:`\"'()]+\.(?:md|txt))", t)
    if not _paths or not os.path.isfile(_paths[0]):
        return None
    try:
        _doc = open(_paths[0], "r", encoding="utf-8", errors="replace").read(30000)
        _prompt = ("Sazmi dokument u TACNO 5 bullet tacaka (svaka pocinje '- '), ukupno najvise 300 rijeci. "
                   "Obavezno pokrij pojmove: consistency, availability, partition, CAP, PACELC. "
                   "Ne izmisljaj cinjenice kojih nema u dokumentu. Vrati SAMO bullet listu.\n\nDOKUMENT:\n%s" % _doc)
        _lr = _nt4_llm(_prompt, max_tokens=900, timeout=35.0)
        if not _lr.get("ok"):
            return None
        _txt = str(_lr.get("text") or "").strip()
        _bul = [ln for ln in _txt.splitlines() if ln.strip().startswith(("- ", "* "))]
        _low = _txt.lower()
        _words = _re.findall(r"[0-9A-Za-zÀ-ž_'’-]+", _txt)
        _need = ("consistency", "availability", "partition", "cap", "pacelc")
        if len(_bul) != 5 or len(_words) > 300:
            return None
        if not all(_n in _low for _n in _need):
            return None
        return {"ok": True, "say": _txt, "steps": 1, "engine": "fast",
                "fastpath": "summary", "bullets": 5, "words": len(_words), "ms": int(_lr.get("ms") or 0)}
    except Exception:
        return None

