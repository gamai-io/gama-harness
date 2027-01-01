"""Extracted from gama_harness (_trim_words) into gama_core.text.trim_words; live harness context resolved at call time."""


def _trim_words(harness, txt, mx, keep_patterns):
    """Trim to <=mx words by sentences; keep sentences with required terms."""
    h = harness
    _re = h._re
    _wc = h._wc
    try:
        s = str(txt or "")
        keep_re = _re.compile("|".join(keep_patterns), _re.I) if keep_patterns else None
        sents = _re.split(r"(?<=[.!?])\s+", s)
        keep, drop = [], []
        for x in sents:
            (keep if (keep_re and keep_re.search(x)) else drop).append(x)
        while _wc(" ".join(keep + drop)) > mx and drop:
            drop.pop()
        out = " ".join(keep + drop[:0] + []).strip() if False else " ".join(keep + drop)
        if _wc(out) > mx:
            out = " ".join(out.split()[:mx])
        return out.strip()
    except Exception:
        return txt

