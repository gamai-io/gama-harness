"""Extracted from gama_harness (_strip_greeting) into gama_core.text.strip_greeting; live harness context resolved at call time."""


def _strip_greeting(harness, say):
    """FAST_CHAT_HIST_V1: za kratke nastavke ukloni vodeci pozdrav ("Tu sam.", "Zdravo!", ...)
    da odgovor ne pocinje iznova razgovor."""
    h = harness
    _re = h._re
    try:
        _s = str(say or "").strip()
        _s2 = _re.sub(r'^(?:(?:tu sam|zdravo|cao|\u0107ao|hej|ej|evo me|dobar dan|dobro jutro)\b[^\n.!?]{0,45}[.!?]\s*)+',
                      '', _s, flags=_re.I).strip()
        if not _s2:
            return _s
        if _s2[:1].islower():
            _s2 = _s2[:1].upper() + _s2[1:]
        return _s2
    except Exception:
        return str(say or "")

