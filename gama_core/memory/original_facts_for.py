"""Extracted from gama_harness (_original_facts_for) into gama_core.memory.original_facts_for; live harness context resolved at call time."""


def _original_facts_for(harness, sid, text):
    """ORIGINAL_FIELD_V1: for 'original X' return the OLDEST value of that exact field.

    original=True by key is not enough: old records could end up under the 'profile'
    key ("Project ... budget was updated to 31,000"), so MIN(id) returned 31,000
    instead of the original 27,450. That's why we filter history by the field from the question.
    """
    h = harness
    _folda = h._folda
    _re = h._re
    _sid_fact_clean = h._sid_fact_clean
    _sid_fact_get = h._sid_fact_get
    try:
        _hist_all = _sid_fact_get(sid, include_history=True) or []
        _qf = _folda(str(text or "").lower())
        _want = [w for w in ("budzet", "rok", "klijent", "tehnicar", "faza", "kontrola", "sponzor", "sifra")
                 if w in _qf]
        if not _want:
            return _sid_fact_get(sid, original=True) or []
        out, seen = [], set()
        for _w in _want:
            _cand = [x for x in _hist_all if _w in _folda(str(x))]
            _num = [x for x in _cand if _re.search(r"\d", str(x))]
            _cand = _num or _cand
            if not _cand:
                continue
            k = _sid_fact_clean(_cand[0])
            if k and k not in seen:
                seen.add(k)
                out.append(k)
            if len(out) >= 3:
                break
        return out
    except Exception:
        return []

