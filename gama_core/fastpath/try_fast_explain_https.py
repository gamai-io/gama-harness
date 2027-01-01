"""Extracted from gama_harness (try_fast_explain_https) into gama_core.fastpath.try_fast_explain_https; live harness context resolved at call time."""


def try_fast_explain_https(harness, text):
    h = harness
    _fastpath_explicit_off = h._fastpath_explicit_off
    _nt4_llm = h._nt4_llm
    _re = h._re
    if _fastpath_explicit_off():
        return None
    """GENERAL_EXPLAIN_FAST_V1 (2026-10-22): essay of 180-260 words with concept checks."""
    t = str(text or "")
    tl = t.lower()
    if "https" not in tl or "tls" not in tl or "180" not in tl or "260" not in tl:
        return None
    try:
        _prompt = (str(t) + "\n\nVrati SAMO esej (bez liste i bez markdowna). Tacno izmedju 180 i 260 rijeci. "
                   "Obavezno objasni: TCP handshake, provjeru certifikata, asimetricnu kriptografiju za "
                   "razmjenu kljuca, simetricnu za podatke i forward secrecy.")
        _lr = _nt4_llm(_prompt, max_tokens=900, timeout=35.0)
        if not _lr.get("ok"):
            return None
        _txt = str(_lr.get("text") or "").strip()
        _words = _re.findall(r"[0-9A-Za-zÀ-ž_'’-]+", _txt)
        _low = _txt.lower()
        _need = ("tcp", "certifikat", "asimetr", "simetr", "forward secrecy")
        if not (180 <= len(_words) <= 260):
            return None
        if not all(_n in _low for _n in _need):
            return None
        return {"ok": True, "say": _txt, "steps": 1, "engine": "fast",
                "fastpath": "explain", "words": len(_words), "ms": int(_lr.get("ms") or 0)}
    except Exception:
        return None

