"""Extracted from gama_harness (_sid_fact_clean) into gama_core.memory.sid_fact_clean; live harness context resolved at call time."""


def _sid_fact_clean(harness, fact):
    """SID_FACT_CLEAN_V1 (2026-12-15, live human test): remove meta prefix/suffix from the remembered
    text ("in this session, just for this session...: ... Just confirm briefly...")."""
    h = harness
    _re = h._re
    try:
        _s = str(fact or "").strip()
        if ":" in _s:
            _pre, _rest = _s.split(":", 1)
            _meta = {"u", "ovoj", "ovom", "sesiji", "za", "ovu", "sesiju", "razgovoru", "samo",
                     "i", "a", "ali", "nemoj", "ne", "upisivati", "upisuj", "globalno", "dodatno",
                     "mi", "memoriju", "mozak", "zapamti", "zapisi", "zabiljezi", "upamti",
                     "sesijski", "ovo", "to", "nista", "ni"}
            _words = _re.sub(r"[^a-z\u010d\u0107\u0161\u017e\u0111\s]", " ", _pre.lower()).split()
            if _rest.strip() and _words and all(w in _meta for w in _words):
                _s = _rest.strip()
        _s = _re.split(r"(?i)\.?\s*(?:samo\s+mi\s+(?:kratko\s+)?potvrdi|nemoj\s+(?:ovo\s+)?upisivati|"
                       r"ne\s+upisuj\s+globalno|i\s+nemoj\s+upisivati)", _s, maxsplit=1)[0].strip(" .;,")
        return _s[:500] or str(fact or "")[:500]
    except Exception:
        return str(fact or "")[:500]

