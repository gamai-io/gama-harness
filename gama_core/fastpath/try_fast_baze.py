"""Extracted from gama_harness (try_fast_baze) into gama_core.fastpath.try_fast_baze; live harness context resolved at call time."""


def try_fast_baze(harness, text):
    h = harness
    _business_signal = h._business_signal
    _folda = h._folda
    _re = h._re
    log = h.log
    mcp_call = h.mcp_call
    if not _business_signal(text):  # BIZ_GATE_V1
        return None
    """BAZE_FP_V1: 'koje sve baze postoje' -> sys.databases (deterministicki, <1s)."""
    t = _folda(str(text or "").lower())
    if not _re.search(r'\bbaz[ae]\b|baz[ae]\s+podataka', t):
        return None
    if 'u bazi' in t or 'iz baze' in t:
        return None
    if not _re.search(r'(koje|koja|koji|lista|popis|nabroj|prikazi|pokazi|sve|postoj|imas?\s+baz|ima\s+baz)', t):
        return None
    try:
        r = mcp_call("sql", {"query": "SELECT name FROM sys.databases ORDER BY name", "db": "appdb"})
        rows = ((r.get("result") or {}) if isinstance(r.get("result"), dict) else {}).get("rows") or r.get("rows") or []
        names = [str(x[0]).strip() for x in rows if x]
        if not names:
            return None
        say = "Na SQL serveru postoje **%d baze**:\n" % len(names) + "\n".join("- %s" % n for n in names)
        return {"ok": True, "say": say, "engine": "db", "fastpath": "baze"}
    except Exception as e:
        log("try_fast_baze greska: %s" % str(e)[:120])
        return None

