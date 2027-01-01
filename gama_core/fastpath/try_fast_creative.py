"""Extracted from gama_harness (try_fast_creative) into gama_core.fastpath.try_fast_creative; live harness context resolved at call time."""


def try_fast_creative(harness, text):
    """CREATIVE_FAST_V1 (2026-11-26): 'give me three ideas / propose a concept / slogan' -> 1 LLM without tools.
    Prevents a creative task from ending up in a tool-loop ('failstreak_best_effort')."""
    h = harness
    _folda = h._folda
    _re = h._re
    _sane_model = h._sane_model
    llm_chat = h.llm_chat
    os = h.os
    try:
        t = str(text or "").strip()
        if not (5 <= len(t) <= 600):
            return None
        _tl = _folda(t.lower())
        if _re.search(r"(?i)\b(fajl|file|docx|pdf|xlsx|csv|baza|sql|kupc|ponud|faktur|zalih|cijen|mail|mejl|posalji)\b", _tl):
            return None
        # se NE smije hvatati za fajlove/puteve/kod/citanje/pokretanje/dijagnostiku.
        if _re.search(r"(?i)(^|\s)(?:/[\w.\-/]+|~/[\w.\-/]+)", t) or _re.search(
                r"(?i)\.(?:py|js|ts|tsx|jsx|json|md|txt|csv|sql|sh|bash|html|css|ya?ml|toml|ini|xml)\b", t):
            return None
        if _re.search(r"(?i)\b(procitaj|pro\u010ditaj|citaj|\u010ditaj|otvori|pokreni|izvrsi|izvr\u0161i|testiraj|pytest|"
                      r"shell|terminal|komand\w*|kod|koda|kodni|python|javascript|funkcij\w*|modul\w*|klas\w*|"
                      r"skript\w*|bug\w*|gre[s\u0161]k\w*|error\w*|linij\w*|debug\w*|dijagnost\w*|provjeri\w*|"
                      r"uporedi\w*|analiziraj\w*|repo\w*|git\b|diff\b|patch\b)\b", _tl):
            return None
        if not _re.search(r"(?i)\b(idej\w*|koncept\w*|predlog\w*|predlo[zž]\w*|osmisli|smisli|strategij\w*|"
                           r"slogan\w*|brend\w*|inovativ\w*|imena? za|naziv[ae]? za)\b", _tl):
            return None
        # CREATIVE_REQ_V1 (2026-11-29): look for a REQUEST, not a statement ("pdv is a tax concept" is a statement).
        if not _re.search(r"(?i)(daj|dajte|predlo\w*|predlo[zž]\w*|smisli|osmisli|trebam|treba mi|napravi|"
                          r"napisi|napi[sš]i|kako bi|koje|koji|izmisli|generi[sš]i|\?|molim)", _tl):
            return None
        _sys = ("Ti si iskusan konsultant. Odgovori konkretno i strukturno: ako se trazi N ideja, daj TACNO N "
                "razlicitih ideja (numerisano), za svaku rizik i kako testirati, pa preporuka. Bez izmisljanja brojeva.")
        _llm = llm_chat([{"role": "system", "content": _sys}, {"role": "user", "content": t}],
                        tools=None, timeout=60, temperature=0.5,
                        model=_sane_model(os.environ.get("GAMA_EXPLAIN_MODEL") or "deepseek/deepseek-flash"))
        _say = ((_llm or {}).get("message") or {}).get("content") or ""
        if not str(_say).strip():
            return None
        return {"ok": True, "say": str(_say).strip()[:3500], "steps": 1, "engine": "creative",
                "fastpath": "creative", "trajectory": [{"tool": "llm_creative", "ok": True}]}
    except Exception:
        return None

