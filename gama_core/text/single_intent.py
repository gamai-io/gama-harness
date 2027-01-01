"""Extracted from gama_harness (_single_intent) into gama_core.text.single_intent; live harness context resolved at call time."""


def _single_intent(harness, t):
    """MULTI_INTENT_GATE_V1: True only if the query is SINGLE-intent (safe for faster fastpaths).
    A complex/multi-step query (multiple verbs / connectors / sentences) must NOT go into an individual fastpath
    (it answers only part) -> goes into the agent loop that executes EVERYTHING. Prevents 'fastpath steals the task'."""
    h = harness
    _re = h._re
    try:
        t = str(t or "")
        if not t.strip():
            return False
        tl = t.lower()
        if len(t.split()) > 45:
            return False
        _sents = [x for x in _re.split(r'[.!?;\n]+', t) if x.strip()]
        if len(_sents) >= 3:
            return False
        _conj = _re.search(r'\b(pa|zatim|nakon|na kraju|i onda|poslije|posle|potom|prvo|drugo|trece|tre\u0107e|sada|te\b|i da\b|plus|onda)\b', tl)
        _verbs = set(_re.findall(
            r'\b(procitaj|pro\u010ditaj|nadji|na\u0111i|napravi|kreiraj|napisi|napi\u0161i|popuni|unesi|izracunaj|izra\u010dunaj|'
            r'saberi|izbroj|reci|prikazi|prika\u017ei|posalji|po\u0161alji|upisi|upi\u0161i|otvori|pokreni|'
            r'skini|dodaj|provjeri|istrazi|istra\u017ei|uporedi|sazmi|sa\u017emi|ukucaj|inventarisi|inventari\u0161i|'
            r'planiraj|razlozi|razlo\u017ei|uradi|pokazi|poka\u017ei|prevedi|analiziraj|ispravi|popravi|testiraj|preimenuj|komituj|'
            r'koliko|kolika|koliku|kolki|ima li|imamo li|koje|koji|koja|sto|što|kolke)\b', tl))
        if len(_verbs) >= 2:
            return False
        _i_conj = _re.search(r'\bi\b', _re.sub(r'(?<=\d)\s+i\s+(?=\d)', '', tl))
        if _i_conj and (len(_verbs) >= 1):
            return False
        if _conj and (_verbs or len(_sents) >= 2):
            return False
        return True
    except Exception:
        return False

