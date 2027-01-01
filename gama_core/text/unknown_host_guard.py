"""Extracted from gama_harness (_unknown_host_guard) into gama_core.text.unknown_host_guard; live harness context resolved at call time."""


def _unknown_host_guard(harness, text):
    """If a machine outside the fleet is explicitly named, ask instead of defaulting to the dispatcher."""
    h = harness
    NODE_ALIASES = h.NODE_ALIASES
    _HOST_ACT_RE = h._HOST_ACT_RE
    _HOST_NONHOST = h._HOST_NONHOST
    _HOST_PREP_RE = h._HOST_PREP_RE
    _HOST_STOPWORDS = h._HOST_STOPWORDS
    _folda = h._folda
    _re = h._re
    try:
        t = str(text or "")
        if len(t) > 160:
            return None
        if _re.search(r"(?i)\b(pregledaj|analiziraj|objasni|uporedi|procitaj|procitaj|pogledaj|istra[z\u017e]i|rezimiraj|sazmi|predlo[z\u017e]i)\b", t):
            return None
        if not _HOST_ACT_RE.search(t):
            return None
        known = set()
        for _n, _als in NODE_ALIASES.items():
            known.add(_n)
            for _a in _als:
                known.add(_folda(str(_a).lower()))
        for _m in _HOST_PREP_RE.finditer(t):
            _raw = _m.group(1)
            tok = _folda(_raw.lower())
            if tok in known or tok in _HOST_NONHOST:
                continue
            if tok in _HOST_STOPWORDS:
                continue
            if _re.search(r"[_./\\]", _raw):
                continue
            if not _re.fullmatch(r"[a-z][a-z0-9\-]{1,30}", tok):
                continue
            _after = t[_m.end():_m.end() + 8]
            if _re.match(r"\.(?:py|js|ts|tsx|jsx|go|rs|java|kt|c|h|cpp|cs|rb|php|sh|sql|md|json|ya?ml|toml|txt|docx?|xlsx?|pdf)\b", _after, _re.I):
                continue
            return {"ok": True, "steps": 0, "fastpath": "ask_host", "trajectory": [],
                    "say": "I'm not sure which machine: **%s** is not in the fleet. Available: workstation, server, nodeb, kuća, remote1, nodel3, localnode, vast, tablet, moto. State the exact name (e.g. „na workstationu“) or „lokalno“." % _raw}
    except Exception:
        pass
    return None

