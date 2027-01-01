"""Extracted from gama_harness (_ans_cache_ok) into gama_core.runtime.ans_cache_ok; live harness context resolved at call time."""


def _ans_cache_ok(harness, text):
    """CACHE_GUARD_V2: plan/task with a contract (steps, word count, bench artifact) is NOT cached."""
    h = harness
    _cli_contract = h._cli_contract
    _folda = h._folda
    _word_range_req = h._word_range_req
    re = h.re
    try:
        raw = str(text or "")
        t = _folda(raw.lower())
        if "/tmp/bench" in raw or "bench_general" in raw:
            return False
        if "samo validan json" in t or "vrati samo numerisani plan" in t or "vrati samo numerisani" in t:
            return False
        if re.search(r"\btacno\s+\d{1,2}\b", t):
            return False
        if _word_range_req(raw):
            return False
        if _cli_contract(raw):
            return False
        try:  # CACHE_NO_WRITE_PLAN_V1: write/app/build plan se nikad ne kesira
            import gama_turnplan as _TPca
            _pca = _TPca.classify(raw)
            if _pca.get("allow_write") and (_pca.get("kind") in ("code_fix", "action") or _pca.get("artifact") in ("app", "code", "doc", "mail", "ponuda")):
                return False
        except Exception:
            pass
        # CACHE_NO_ACTION_V1 (2026-11-27): akcioni/kod zahtjev se NE kesira — ponovljeni
        if re.search(r"(?i)\b(napravi|napi[sš]i|kreiraj|obri[sš]i|preimenuj|pokreni|instaliraj|"
                     r"po[sš]alji|popravi|refaktor\w*|deploy|commit|push|ukloni|dodaj)\b", raw):
            return False
        return True
    except Exception:
        return False

