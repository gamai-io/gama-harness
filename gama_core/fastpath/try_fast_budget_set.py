"""Extracted from gama_harness (try_fast_budget_set) into gama_core.fastpath.try_fast_budget_set; live harness context resolved at call time."""


def try_fast_budget_set(harness, text):
    """BUDGET_SET_V1: 'budget is 1000', 'actually the budget is 500' -> remember in the session."""
    h = harness
    _BUDGET_CTX = h._BUDGET_CTX
    _CUR_SID_V = h._CUR_SID_V
    _re = h._re
    time = h.time
    try:
        t = str(text or "").strip()
        # odgovorila "Budzet: 800.00 KM" i pojela cijeli zadatak (global_personas traveler FAIL).
        if len(t) > 90:
            return None
        if _re.search(r"(?i)(planiraj|napravi|napi[sš]i|tabel|daj|predlo[zž]i|analiz|uporedi|objasni|"
                      r"izra[cč]unaj|procijeni|koliko\s+(komada|kom|puta|dana)|nav[eė]di|prika[zž]i|"
                      r"organizuj|isplaniraj)", t):
            return None
        m = _re.search(r"(?i)^\s*(?:ipak\s+)?(?:je\s+)?bud[zž]et\w*\s*(?:je|:)?\s*(\d[\d\.,]*)\s*$", t)
        if not m:
            m = _re.search(r"(?i)(?:postavi|stavi|unesi|zapamti)\s+bud[zž]et\w*\s*(?:na|:)?\s*(\d[\d\.,]*)", t)
        if not m:
            return None
        _sid = str(_CUR_SID_V.get() or "")
        _v = float(m.group(1).replace(".", "").replace(",", "."))
        _cm = _re.search(r"\b([A-Za-z]{2,12}\s?\d{1,6})\b", t)
        _BUDGET_CTX[_sid] = {"km": _v, "ts": time.time(),
                             "code": (_cm.group(1).replace(" ", "").upper() if _cm else None)}
        return {"ok": True, "say": "Budget: **%.2f KM**." % _v, "steps": 1,
                "fastpath": "budget_set", "trajectory": []}
    except Exception:
        return None

