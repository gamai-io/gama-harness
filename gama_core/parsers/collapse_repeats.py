"""Extracted from gama_harness (gama_collapse_repeats); live harness context resolved at call time."""


def collapse_repeats(harness, s):
    """REPEAT_FIX_V1: skrati degenerisane repove (ponovljeni tokeni/fraze/lines)."""
    h = harness
    _re = h._re
    if not s:
        return s
    t = str(s)
    _tail = ""
    if len(t) > 12000:
        _tail = t[12000:]
        t = t[:12000]
    # 1) junk tagovi tipa </last>, </assistant>
    t = _re.sub(r'</?\s*(?:last|assistant|user|system|tool|function)\s*>', '', t, flags=_re.I)
    # 2) ista rijec 3+ puta zaredom
    t = _re.sub(r'\b(\w+)(?:\s+\1\b){2,}', r'\1', t, flags=_re.I)
    # 3) ista fraza (2-6 rijeci) 2+ puta zaredom
    for n in range(2, 7):
        t = _re.sub(r'((?:\b\w+\b\s+){%d}\b\w+\b)(?:\s+\1){2,}' % (n - 1), r'\1', t, flags=_re.I)
    # 4) isti proizvoljni isjecak (3-80 znakova) 4+ puta zaredom
    t = _re.sub(r'(.{3,40}?)\1{3,}', r'\1', t, flags=_re.S)
    t = t + _tail
    # 5) mnogo identicnih linija
    lines = t.splitlines()
    out = []
    prev = None
    rep = 0
    for ln in lines:
        if ln.strip() == (prev or "").strip() and ln.strip():
            rep += 1
            if rep >= 2:
                continue
        else:
            rep = 0
        out.append(ln)
        prev = ln
    return "\n".join(out).strip()


