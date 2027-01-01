"""Extracted from gama_harness (try_fast_changelog) into gama_core.fastpath.try_fast_changelog; live harness context resolved at call time."""


def try_fast_changelog(harness, text):
    h = harness
    _fastcheck = h._fastcheck
    _fastpath_off = h._fastpath_off
    _re = h._re
    log = h.log
    requests = h.requests
    if _fastpath_off():
        return None
    try:
        t = _fastcheck(str(text or "")).lower()
        if _re.search(r"(kupc|konto|faktur|ra[cč]un|cijen|zalih|lager|artikl|ponud|promet|ulaz robe)", t):
            return None
        if _re.search(r"(sta se (mi)?jenja|change ?log|koje su izmjene|revizij|(zadnj\w*|posljednj\w*)\s*(izmjen|promjen|update|verzij|nadograd|izmjena)|\bizmjen)", t):
            r = requests.get("http://127.0.0.1:7123/events?n=15", timeout=10)
            ev = (r.json() or {}).get("events") or []
            if not ev:
                return {"ok": True, "say": "No changes recorded.", "steps": 1, "fastpath": "changelog"}
            lines = ["**GAMA change-log (zadnjih %d):**" % len(ev)]
            for e in reversed(ev):
                lines.append("- `%s` [%s] %s" % (e.get("t",""), e.get("where","?"), str(e.get("what",""))[:120]))
            return {"ok": True, "say": "\n".join(lines), "steps": 1, "fastpath": "changelog", "engine": "events"}
    except Exception as e:
        log("try_fast_changelog greska: %s" % str(e)[:120])
    return None

