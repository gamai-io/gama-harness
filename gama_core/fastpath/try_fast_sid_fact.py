"""Extracted from gama_harness (try_fast_sid_fact) into gama_core.fastpath.try_fast_sid_fact; live harness context resolved at call time."""


def try_fast_sid_fact(harness, text, sid=None):
    """SID_FACT_RECALL_FP_V1 (2026-11-18): 'koja je sifra?' -> answer from THIS session
    (session facts take precedence over old brain records). 0 LLM, <5 ms."""
    h = harness
    _TL_FAST = h._TL_FAST
    _folda = h._folda
    _re = h._re
    _sid_fact_get = h._sid_fact_get
    re = h.re
    try:
        if not sid:
            return None
        if getattr(_TL_FAST, "off", None) not in (None, False, 0):
            return None
        facts = _sid_fact_get(sid)
        if not facts:
            return None
        t = _folda(str(text or "").lower())
        if not _re.search(r"\b(koja|koji|koje|sta|\u0161ta|podsjeti|sjeti|koji bese|koji be\u0161e|koji je bio)\b", t):
            return None
        qt = set(re.findall(r"[a-z0-9]{3,}", t)) - set(
            "koja koji koje sta sta je bio bila bilo test the and for with ovo ono".split())
        _GEN = {"sifra", "kod", "test", "broj", "ref", "cijena", "key", "token", "label"}
        best, bestsc = None, 0.0
        for f in reversed(facts):
            ft = set(re.findall(r"[a-z0-9]{3,}", _folda(str(f).lower())))
            if not ft:
                continue
            common = qt & ft
            inter = len(common)
            strong = common - _GEN
            sc = inter / float(max(1, len(ft)))
            if (inter >= 2 or (strong and inter >= 1)) and sc > bestsc:
                best, bestsc = f, sc
        if best is not None and bestsc >= 0.30:
            return {"ok": True, "say": "From this session: \"%s\"" % str(best)[:300],
                    "steps": 0, "fastpath": "sid_fact", "trajectory": []}
    except Exception:
        pass
    return None

