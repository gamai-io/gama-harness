"""Extracted from gama_harness (gama_sc_numeric_ok); live harness context resolved at call time."""


def sc_numeric_ok(harness, raw):
    """SC_NUMERIC_V1 (2026-11-21): under AGENT_FIRST allow determinism ONLY for
    strict numeric/currency/date patterns (exchange rate). Everything else goes to the agent."""
    h = harness
    _re = h._re
    os = h.os
    try:
        if str(os.environ.get("GAMA_SC_NUMERIC", "1")).strip().lower() in ("0", "false", "off", "no"):
            return False
        t = str(raw or "").strip().lower().replace("\n", " ")
        if not t or len(t) > 120:
            return False
        if _re.search(r"(?i)\b(uporedi|poredi|razlik\w*|korak\s+po|objasni|analiziraj|izvedi|doka[zž]i)\b", t):
            return False
        if "pdv" in t:
            if _re.search(r"(?i)\b(ponud\w*|faktur\w*|broj|br\.?|#|sifra|šifra|kupac|narudzb\w*)\b", t):
                return False
            if _re.search(r"\d+(?:[.,]\d+)?\s*(?:km|bam|maraka|marak|eur|eura|euro|€)", t):
                return True
            if _re.search(r"(?i)(?:\bna|\bod|\biznos|\bosnovic\w*|\bcena|\bcijena)\s+\d", t):
                return True
            if _re.search(r"\d+\s*(?:sa|s|bez|\+)\s*pdv", t):
                return True
            return False
        if _re.search(r"\d+(?:[.,]\d+)?\s*(?:%|posto|procenata)\s*od\s*\d", t):
            return True
        if _re.search(r"\d+(?:[.,]\d+)?\s*(?:eur|eura|euro|€)\s*(?:u|na|->|=>)\s*(?:km|bam|maraka|marak)", t):
            return True
        if _re.search(r"\d+(?:[.,]\d+)?\s*(?:km|bam|maraka|marak)\s*(?:u|na|->|=>)\s*(?:eur|eura|euro|€)", t):
            return True
        if _re.fullmatch(r"(?:koji\s+je\s+)?(?:danas\s+)?(?:datum|dan|dan\s+danas)[?!.]*", t) or \
           _re.fullmatch(r"koji\s+je\s+danas\s+(?:dan|datum)[?!.]*", t):
            return True
        return False
    except Exception:
        return False


