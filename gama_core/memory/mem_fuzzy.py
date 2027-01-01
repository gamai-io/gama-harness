"""Extracted from gama_harness (gama_mem_fuzzy); live harness context resolved at call time."""


def mem_fuzzy(harness, q, k=6, per_file=2):
    """FUZZY_MEM_V1: tolerant search of our memory — ignores typos, diacritics and
    stop-words; finds lines from ~/.agents/memory/{gama,transakcije}/*.md (difflib fallback)."""
    h = harness
    _FUZZ_STOP = h._FUZZ_STOP
    _external_profile = h._external_profile
    _folda = h._folda
    _mem_drop_line = h._mem_drop_line
    _mem_lines = h._mem_lines
    _re = h._re
    log = h.log
    os = h.os
    if _external_profile():
        return ""
    import difflib as _dl
    try:
        toks = []
        for w in _re.findall(r"[A-Za-z0-9\u00c0-\u024f]{3,}", str(q or "")):
            fw = _folda(w.lower())
            if fw in _FUZZ_STOP or len(fw) < 3 or fw in toks:
                continue
            toks.append(fw)
        if not toks:
            return ""
        cand = []
        for fn, s, fl, words in _mem_lines():
            sc = 0.0
            hits = 0
            for t in toks:
                if t in fl:
                    sc += 1.2
                    hits += 1
            if hits:
                cand.append([sc, fn, s, fl, words])
        if cand:
            # MEM_FUZZY_BUDGET_V1 (2026-12-13, mjereno: difflib.ratio() nad velikim rijecnikom
            # Hard budget + candidate/word limit; fuzzy is an ADD-ON, never a critical path.
            import time as _mt
            _mf0 = _mt.time()
            try:
                _mf_budget = float(os.environ.get("GAMA_MEM_FUZZY_BUDGET", "1.5") or 1.5)
            except Exception:
                _mf_budget = 1.5
            cand = cand[:300]
            _mf_stop = False
            for row in cand:
                if _mf_stop:
                    break
                fl, words = row[3], row[4][:400]
                for t in toks:
                    if _mf_stop:
                        break
                    if t in fl or len(t) < 4:
                        continue
                    if (_mt.time() - _mf0) > _mf_budget:
                        log("MEM_FUZZY_BUDGET_V1: prekinuto poslije %.1fs (fuzzy je dodatak)" % _mf_budget, "warn")
                        _mf_stop = True
                        break
                    best = 0.0
                    for w in words:
                        if len(w) < 4 or abs(len(w) - len(t)) > 3:
                            continue
                        if t[0] == w[0] or t[-1] == w[-1] or t[:2] == w[:2]:
                            r = _dl.SequenceMatcher(None, t, w).ratio()
                            if r > best:
                                best = r
                    if best >= 0.85:
                        row[0] += 1.0
                    elif best >= 0.60 and len(t) >= 6:
                        row[0] += best * 0.5
        scored = [r for r in cand if r[0] >= 1.3]
        if not scored:
            return ""
        scored.sort(key=lambda x: -x[0])
        out, seen, fc = [], set(), {}
        for sc, fn, s, fl, words in scored:
            key = s[:80]
            if key in seen or fc.get(fn, 0) >= per_file:
                continue
            if _mem_drop_line(s):  # MEM_SANITIZE_V1
                continue
            seen.add(key)
            fc[fn] = fc.get(fn, 0) + 1
            out.append("- [%s] %s" % (fn, s[:280]))
            if len(out) >= int(k):
                break
        return "\n".join(out)
    except Exception:
        return ""


