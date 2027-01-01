"""Extracted from gama_harness (_json_enforce) into gama_core.llm.json_enforce; live harness context resolved at call time."""


def _json_enforce(harness, query, say, want):
    h = harness
    _json_extract = h._json_extract
    _re = h._re
    json = h.json
    llm_chat = h.llm_chat
    if not want or not say:
        return say
    _orig = str(say)
    try:
        json.loads(_orig.strip())
        return _orig  # already pure JSON
    except Exception:
        pass
    _q_only = bool(_re.search(
        r"(?i)(samo\s+json|json\s+only|isklju[cč]ivo\s+json|vrati\s+(?:samo\s+)?json|"
        r"odgovori\s+(?:samo\s+)?json|bez\s+(?:ikakvog\s+)?(?:teksta|objasnjenja|obja[sš]njenja|markdown)|"
        r"only\s+(?:valid\s+)?json|output\s+only\s+json)", str(query or "")))
    _obj = _json_extract(_orig)
    if _obj is not None:
        if not _q_only and len(_orig.strip()) > 200:
            return _orig  # JSON_ENFORCE_NO_TRUNC_V1: report with JSON blocks stays intact
        try:
            return json.dumps(_obj, ensure_ascii=False, indent=2)
        except Exception:
            return _orig
    if not _q_only:
        return _orig
    try:
        _r = llm_chat([{"role": "system", "content": "Ti si pretvarac formata. Vrati ISKLJUCIVO validan JSON (bez markdown ograda, bez teksta prije/poslije)."},
                       {"role": "user", "content": "Zahtjev korisnika: %s\n\nPodaci (moze biti tabela/tekst):\n%s\n\nVrati JSON." % (str(query)[:400], str(say)[:3000])}], timeout=40)
        _o = ((_r.get("message") or {}).get("content") or "").strip() if _r.get("ok") else ""
        _obj = _json_extract(_o)
        if _obj is not None:
            return json.dumps(_obj, ensure_ascii=False, indent=2)
    except Exception:
        pass
    return say

