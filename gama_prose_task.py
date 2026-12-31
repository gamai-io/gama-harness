"""Extracted from gama_harness (gama_prose_task); live harness context resolved at call time."""


def prose_task(harness, text):
    """PROSE_NO_TOOLS_V1 (2026-11-23): a pure prose task -> no tools/plan."""
    h = harness
    _re = h._re
    _turn_route = h._turn_route
    os = h.os
    try:
        t = str(text or "").lower()
        if not t or len(t) > 1200:
            return False
        # ROUTE_PROSE_V1: prose only when router says single prose intent.
        try:
            _rr0 = _turn_route(str(text or ""))
            if not _rr0.get("allow_fastpath") or _rr0.get("owner") != "prose":
                return False
        except Exception:
            pass
        # PROSE_RECALL_GUARD_V1 (2026-12-15, live human test): eksplicitno sesijsko prisjecanje
        if _re.search(r"(?i)(iz\s+sje[cć]anj|sje[cć]anj\w*\s+ove\s+sesije|"
                      r"\u0161ta\s+si\s+zapamtio|sta\s+si\s+zapamtio|\u0161ta\s+smo\s+zapamtili|"
                      r"sta\s+smo\s+zapamtili|podsjeti\s+me\s+na)", t):
            return False
        try:
            import gama_turnplan as _TPp
            _pp = _TPp.classify(str(text or ""))
            if _pp.get("allow_write") and (_pp.get("kind") in ("code_fix", "action") or _pp.get("artifact") in ("app", "code", "doc", "mail", "ponuda")):
                return False
        except Exception:
            pass
        if _re.search(r"(?i)(pdf|docx|xlsx|\bword\b|\bexcel\b|fajl|file|dokument|zakazi|zaka\u017ei|podsjetnik|posalji|po\u0161alji|\bmail\b|mejl|\bemail\b|nacrt|schedule|\bsql\b|baza)", t):
            return False
        # (dokaz: "koliko ERROR linija u /tmp/pt3/big.log" -> engine=prose "nemam pristup alatima").
        for _pp in _re.findall(r"(/[^\s,;:()\[\]'\"]+)", str(text or ""))[:4]:
            if os.path.isfile(_pp):
                return False
        # Proof: "u /tmp/.../izvjestaj.md napisi izvjestaj.md sa tri sekcije" -> PROSE_TASK_V2,
        if _re.search(r"(?i)(?<![A-Za-z0-9_])/(?:tmp|root|home|opt|var|srv|mnt)/", str(text or "")):
            return False
        if _re.search(r"(?i)\b[\w\-.]+\.(?:md|txt|json|csv|py|sh|js|ts|docx|xlsx|pdf)\b", str(text or "")):
            return False
        # PROSE_FUZZY_V1 (2026-11-27): typos ("nmisi mi tri rzloga zsto je test vazn")
        # are still a prose task — otherwise they end up in the agent loop (25 s) unnecessarily.
        try:
            import difflib as _dl
            _ws = _re.findall(r"[a-z\u010d\u0107\u0161\u017e\u0111]+", t)
            _V = ("napisi", "sastavi", "objasni", "reci", "navedi", "nabroji", "predlozi", "prevedi", "opisi")
            _N = ("rijeci", "razloga", "prednosti", "primjera", "savjeta", "koraka", "ideja", "bulleta",
                  "tekst", "navika", "pravila", "znakova")
            if any(_dl.SequenceMatcher(None, w, x).ratio() >= 0.70 for w in _ws[:4] for x in _V) and \
               any(_dl.SequenceMatcher(None, w, x).ratio() >= 0.70 for w in _ws for x in _N):
                return True
        except Exception:
            pass
        if len(t) <= 180 and _re.search(r"(?i)^\s*(koji|koja|koje|\u0161ta|sta|gdje|gde|kako|zasto|za\u0161to|koliko|"
                                        r"what|how|why|when|where|who|which|is|are|can|could|should|would)\b", t) \
           and not _re.search(r"(?i)(fajl|file|/|\b(sql|baza|upit|query)\b|baz\w*|kupc\w*|kupaca|cijen\w*|zalih\w*|"
                              r"ponud\w*|faktur\w*|\bpdv\b|stanje|log\b|proces|ram\b|disk|servis|cvor\w*|"
                              r"masin\w*|ma\u0161in\w*|gpu|repo\w*|deploy|port\b|konto|budzet|bud\u017eet|"
                              r"zapamti|memorij\w*|brain|zapisan\w*|sesij\w*)", t):
            return True
        if len(t) <= 160 and _re.search(r"(?i)\b(dali|da li|jel|je li)\b.{0,80}\b(bolj[ei]|isplati|vrijedi|treba|preporu\w*)\b", t):
            return True
        if _re.search(r"(?i)\b(navedi|nabroji|izlistaj|daj|give|list|name|provide)\b.{0,50}\b(razlog\w*|prednost\w*|primjer\w*|"
                      r"savjet\w*|korak\w*|idej\w*|trik\w*|man\w*|\u010dinjenic\w*|cinjenic\w*|navik\w*|"
                      r"preporuk\w*|pravil\w*|znak\w*|pitanj\w*|reasons?|benefits?|examples?|tips?|steps?|ideas?|facts?|rules?|"
                      r"advantages?|recommendations?)\b", t):
            return True
        if _re.search(r"(?i)\b(napisi|napi\u0161i|sastavi|reci|objasni|prevedi|ispri\u010daj|opisi|napravi|pripremi|sumiraj|rezimiraj|"
                      r"write|compose|draft|prepare|summarize|summarise|explain|describe|translate|tell)\b", t) and \
           _re.search(r"(?i)\b(rije[c\u010d]\w*|re[c\u010d]enic\w*|tekst\w*|pri[c\u010d]\w*|esej\w*|opis\w*|"
                      r"sa[z\u017e]etak|sazetak|pismo|email\w*|prevod\w*|pjesm\w*|bullet\w*|"
                      r"tabel\w*|list[ua]\w*|navik\w*|savjet\w*|korak\w*|words?|sentences?|text|stor(?:y|ies)|poem|essays?|"
                      r"articles?|description|summary|letter|translation|bullets?|table|list|tips|steps|reasons?|ideas?)\b", t):
            return True
        if len(t) < 220 and _re.search(r"(?i)^\s*(objasni|reci|prevedi|\u0161ta je|sta je|zasto|za\u0161to|"
                                        r"explain|tell|translate|what is|what's|why|how|describe)\b", t):
            return True
    except Exception:
        pass
    return False


