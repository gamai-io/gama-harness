"""Extracted from gama_harness (gama_strip_unverified_sources); live harness context resolved at call time."""


def strip_unverified_sources(harness, say):
    """REFLECT_SOURCE_STRIP_V1 (CMP3 M06): if the answer refuses/fabricates nothing but appends an 'Izvori:' block
    with invented URLs (e.g. https://sweepersuton.co.uk/), strip those source lines. Only source blocks/bullets,
    never links inside the main body."""
    h = harness
    log = h.log
    re = h.re
    try:
        _s = str(say or "")
        if (not _s) or ("http://" not in _s and "https://" not in _s):
            return say
        if not re.search(r"(?i)(ne mogu|ne postoji|izmi[sš]ljen|neprovjer|nema[m]?\s+(?:podatak|izvor)|"
                         r"ne mogu\s+(?:dati|navesti|potvrditi)|nije\s+mogu[cć]e\s+provjeriti)", _s):
            return say
        _lines = _s.splitlines()
        _kept = []
        _skip_src = False
        for _ln in _lines:
            _st = _ln.strip()
            if re.match(r"(?i)^(?:[-*•]\s*)?(izvori?|izvor[i]?|sources?|references?|literatura)\s*:", _st):
                _skip_src = True
                continue
            if _skip_src:
                if _st == "":
                    _skip_src = False
                    continue
                if re.match(r"(?i)^[-*•]\s*https?://\S+$", _st):
                    continue
                _skip_src = False
            if re.match(r"(?i)^[-*•]\s*https?://\S+\s*$", _st):
                continue
            _kept.append(_ln)
        _out = "\n".join(_kept).strip()
        if _out:
            try:
                log("REFLECT_SOURCE_STRIP_V1: uklonjen Izvori/URL blok iz odbijenog odgovora")
            except Exception:
                pass
            return _out
        return say
    except Exception:
        return say


