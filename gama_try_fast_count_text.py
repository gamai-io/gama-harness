"""Extracted from gama_harness (gama_try_fast_count_text); live harness context resolved at call time."""


def try_fast_count_text(harness, text):
    """COUNT_IN_TEXT_V1: "how many times does word X repeat" -> exact count (deterministic).

    Before: the model said 300 for 350 repetitions (wrong number). Numbers must be exact.
    """
    h = harness
    _re = h._re
    log = h.log
    try:
        t = str(text or "")
        if not (10 <= len(t) <= 20000):
            return None
        # COUNT_BOUNDARY_V2 (2026-12-15, live audit): substring "count" u "account" i "rec"
        _mq = _re.search(r"(?i)(\bkoliko\s+puta\b|\bprebroj\b|\bizbroj\b|"
                         r"\bhow\s+many\s+times\b|\bcount\s+(?:the\s+)?(?:occurrences|word|times|how\s+many)\b|"
                         r"\bword\s+count\b)", t)
        if not _mq:
            return None
        _mw = _re.search(r"(?i)\b(?:rije[c\u010d]|rec|re\u010d|word|fraza|string)\b\s*[:\"']?\s*[\"'\u201e\u201c]?([^\"'\u201c\u201d\s,.!?]{1,40})", t)
        if not _mw:
            _mw = _re.search(r"[\"\u201e\u201c']([^\"'\u201c\u201d]{2,40})[\"\u201d\u2018']", t)
        if not _mw:
            return None
        _w = _mw.group(1).strip()
        if not _w or len(_w) < 2 or _w.lower() in ("se", "u", "tekstu", "tekst", "prethodnom"):
            return None
        # Proof: Exercism "book-store" instructions contain "count"/quotes -> the shortcut answered
        # "Rijec 'i' se ponavlja 1 puta" i pojela zadatak (20 testova palo, cost $0).
        if _re.search(r"(?i)(implementiraj|testovi\b|test_|pytest|folderu|\brepo\b|\.py\b|\.js\b|"
                      r"funkcij\w*|klas[au]\b|modul\b|ne mijenjaj test)", t):
            return None
        _data = t[:_mq.start()]
        if len(_data.strip()) < 20:
            return None
        _n = len(_re.findall(r"(?<![\w\u010d\u0107\u0161\u017e\u0111])" + _re.escape(_w) +
                             r"(?![\w\u010d\u0107\u0161\u017e\u0111])", _data, _re.I))
        log("COUNT_IN_TEXT_V1: '%s' -> %d" % (_w[:20], _n))
        return {"ok": True, "engine": "count", "fastpath": "count_in_text", "steps": 1, "verified": True,
                "say": "Riječ „%s“ se u datom tekstu ponavlja **%d** puta (prebrojano tačno, %d znakova teksta)."
                       % (_w, _n, len(_data)),
                "trajectory": [{"tool": "count", "args": {"word": _w, "chars": len(_data)}, "ok": True}]}
    except Exception:
        return None


