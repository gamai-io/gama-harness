"""Extracted from gama_harness (gama_global_fact_match); live harness context resolved at call time."""


def global_fact_match(harness, text):
    """MEMORY_SERVICE_V1: relevantnost/scope/supersede iz jedne tabele; fallback stari list."""
    h = harness
    _global_fact_get = h._global_fact_get
    _re = h._re
    try:
        import gama_memory_service as _MSg
        _allow_pii = bool(_re.search(r"(?i)(email|mejl|mail|telefon|tel\b|adresa|kontakt|kupac|klijent|ko je|kako se zove)", str(text or "")))
        _hits = _MSg.recall(str(text or ""), sid="", k=3, allow_pii=_allow_pii)
        for _h in _hits:
            if _h.get("type") in ("fact", "preference", "entity") and str(_h.get("value") or "").strip():
                return str(_h["value"])
        return ""
    except Exception:
        pass
    try:
        _t = str(text or "").lower()
        # GLOBAL_FACT_TOKENS_V1: short nouns ("kod", "test") are carriers, must not be dropped
        _toks = [w for w in _re.findall(r"[a-zA-Z0-9\u00c0-\u024f-]{3,}", _t)
                 if (any(c.isdigit() for c in w) or len(w) >= 3)]
        # GLOBAL_FACT_TOKENS_V1: ne izbacuj imenice iz pitanja ("kod", "test", "projekat") —
        _STOP = {"koji", "koja", "koje", "kako", "zasto", "gdje", "kada", "sada", "reci", "kazi",
                 "molim", "hvala", "zove", "tamo", "ovdje", "nase", "mislis", "misliš", "kakav",
                 "kakva", "kakvo", "onaj", "ona", "ono", "taj", "ta", "to"}
        _toks = [w for w in _toks if w not in _STOP]
        if not _toks:
            return ""
        _best, _sc = "", 0
        for _f in _global_fact_get():
            _fl = _f.lower()
            _s = 0
            for w in _toks:
                # PLAVA-7 beat KAMEN-91). 5-char prefix + higher weight for tokens
                # with a digit (KAMEN-91 is unique).
                _hit = (w in _fl) or (len(w) >= 5 and w[:5] in _fl)
                if _hit:
                    _s += 3 if any(c.isdigit() for c in w) else 1
            if _s >= _sc and _s > 0:  # >=: kod izjednacenja noviji (kasniji) fakt pobijedjuje
                _best, _sc = _f, _s
        return _best if _sc >= 1 else ""
    except Exception:
        return ""


