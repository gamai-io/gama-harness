"""Extracted from gama_harness (_word_range_fix) into gama_core.text.word_range_fix; live harness context resolved at call time."""


def _word_range_fix(harness, text, say):
    """WORD_RANGE_FIX_V1 (2026-10-24): for an exact contract 'N-M words' deterministically trim
    the answer to <=M (preserving key terms). Return (ok, text)."""
    h = harness
    _re = h._re
    _trim_words = h._trim_words
    _wc = h._wc
    _word_range_req = h._word_range_req
    log = h.log
    try:
        _wr = _word_range_req(text)
        if not _wr:
            return (True, say)
        _w = _wc(say)
        if _wr[0] <= _w <= _wr[1]:
            return (True, say)
        if _w > _wr[1]:
            _pats = ["kopij", "medij", "lokacij", "backup", "oporav", "provjer", "primjer",
                     "sigurnosn", "podat"]
            try:
                _m = _re.search(r"(?is)objasni:(.+?)(?:$|\.)", str(text))
                if _m:
                    _pats += [x.strip() for x in _re.split(r"[,;]", _m.group(1)) if len(x.strip()) > 6]
            except Exception:
                pass
            _fix = _trim_words(say, _wr[1], _pats)
            if _wr[0] <= _wc(_fix) <= _wr[1]:
                log("WORD_RANGE_TRIM_V1: %d -> %d rijeci (max %d)" % (_w, _wc(_fix), _wr[1]))
                return (True, _fix)
        return (False, say)
    except Exception:
        return (True, say)

