"""Extracted from gama_harness (gama_try_fast_recap); live harness context resolved at call time."""


def try_fast_recap(harness, text):
    """RECAP_FP_V1 (09.10.2026): 'what did we (yesterday/today) upgrade/do...' -> memory (by keywords) + change-log. Fast and without wandering."""
    h = harness
    _GAMA_AGENTS_DIR = h._GAMA_AGENTS_DIR
    _fastcheck = h._fastcheck
    _fastpath_off = h._fastpath_off
    _profile_full = h._profile_full
    _re = h._re
    log = h.log
    requests = h.requests
    if _fastpath_off():
        return None
    try:
        raw = str(text or "")
        t = _fastcheck(raw).lower()
        if _profile_full() and _re.search(r"(memorij|gamai\s*lab|nodev2|sigil|gama[_ ]shell)", t):
            return None  # FULL_MEMORY_FP_V1: let the agent call memory_search for explicit memory/lab questions
        if _re.search(r"(kupc|konto|faktur|ra[cč]un|cijen|zalih|lager|artikl|ponud|promet|ulaz robe)", t):
            return None
        if not _re.search(r"(sta|sto) (smo|je|se).{0,25}(urad|radil|nadograd|mijenj|promijen|dodali|unaprij|naprav)|nadogradnj|sta je novo|recap|rezime|sta se radilo|istorij(a)?\s*(izmjen|sistema|promjena)", t):
            return None
        _stop = set("sta sto smo ste je se u na i sa za od do sistem sistemu juce jucer danas zadnjih dana nadogradili uradili radili mijenjali promijenili dodali novo naj noviji nam nas".split())
        kws = [w for w in _re.findall(r"[a-zčćžšđ]{3,}", t) if w not in _stop]
        kws = list(dict.fromkeys(kws))[:8]
        lines = []
        try:
            import glob as _glob
            hits = []
            for fp in _glob.glob((_GAMA_AGENTS_DIR + "/memory/gama/*.md")) + _glob.glob((_GAMA_AGENTS_DIR + "/memory/transakcije/*.md")):
                try:
                    s = open(fp, encoding="utf-8", errors="replace").read()
                except Exception:
                    continue
                sl = s.lower()
                for ln in s.splitlines():
                    l2 = ln.lower()
                    sc = 0
                    for k in kws:
                        if k in l2 or (len(k) >= 6 and k[:5] in l2):
                            sc += 1
                    if sc > 0:
                        hits.append((sc, fp.split("/")[-1], ln.strip()[:220]))
            hits.sort(key=lambda x: -x[0])
            if hits:
                lines.append("**Iz memorije (najrelevantnije):**")
                seen = set()
                for sc, fn, ln in hits:
                    if ln in seen or len(seen) >= 12:
                        continue
                    seen.add(ln)
                    lines.append("- `%s` %s" % (fn, ln))
        except Exception:
            pass
        try:
            ev = (requests.get("http://127.0.0.1:7123/events?n=15", timeout=8).json() or {}).get("events") or []
            if ev:
                lines.append("\n**Zadnje izmjene (change-log):**")
                for e in reversed(ev[:8]):
                    lines.append("- `%s` [%s] %s" % (e.get("t", ""), e.get("where", "?"), str(e.get("what", ""))[:110]))
        except Exception:
            pass
        if lines:
            return {"ok": True, "say": "\n".join(lines), "steps": 1, "fastpath": "recap", "engine": "recap"}
    except Exception as e:
        log("try_fast_recap greska: %s" % str(e)[:120])
    return None


