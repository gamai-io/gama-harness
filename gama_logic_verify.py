"""Logic linear-ordering verifier (LOGIC_PARSE/SOLVE/DET_V1); live harness context resolved at call time."""


def logic_who(harness, tok, cast):
    """LOGIC_WHO_V1: name from text -> cast (case-tolerant: Ana/Ane, Dario/Dariu), only if unambiguous."""
    h = harness
    _folda = h._folda
    try:
        t = _folda(str(tok or "").lower())
        exact = [c for c in cast if t == c]
        if len(exact) == 1:
            return exact[0]
        cand = []
        for c in cast:
            if len(t) < 3 or len(c) < 3:
                continue
            if t[:3] == c[:3]:
                cand.append(c)
            elif t[:2] == c[:2] and (
                    c.startswith(t) or t.startswith(c)
                    or (t[-1] in "aeiou" and c[-1] in "aeiou")):
                cand.append(c)
        return cand[0] if len(cand) == 1 else None
    except Exception:
        return None


def logic_parse(harness, text):
    """LOGIC_PARSE_V1: (cast_folded, orig_map, constraints) for linear orderings; None if not reliable."""
    h = harness
    _folda = h._folda
    _logic_who = h._logic_who
    _re = h._re
    try:
        import itertools as _it
        raw = str(text or "")
        if not _re.search(r"\b(sjede|stoje|sjedi|stoji)\b", raw.lower()):
            return None
        first = _re.split(r"[.!?]", raw, 1)[0]
        orig, cast = {}, []
        for m in _re.finditer(r"\b([A-Z\u010c\u0106\u017d\u0160\u0110][a-z\u010d\u0107\u017e\u0161\u0111]{2,})\b", first):
            w = _folda(m.group(1).lower())
            if w not in orig:
                orig[w] = m.group(1)
                cast.append(w)
        if len(cast) < 3 or len(cast) > 8:
            return None

        def _who(tok):
            return _logic_who(tok, cast)

        cons = []
        for sent in _re.split(r"[.!?]\s*", raw):
            sl = _folda(sent.lower())
            m = _re.search(r"\b([a-z\u010d\u0107\u017e\u0161\u0111]{2,})\s+je\s+(?:prvi|prva)\b", sl)
            if m and _who(m.group(1)):
                cons.append(("first", _who(m.group(1)), None))
            m = _re.search(r"\b([a-z\u010d\u0107\u017e\u0161\u0111]{2,})\s+(?:nije|nije\s+ni)\s+(?:prva|prvi)\s+ni\s+(?:zadnja|zadnji|posljednja|posljednji)", sl)
            if m and _who(m.group(1)):
                cons.append(("mid", _who(m.group(1)), None))
            m = _re.search(r"\b([a-z\u010d\u0107\u017e\u0161\u0111]{2,})\s+je\s+(?:zadnji|zadnja|posljednji|posljednja)\b", sl)
            if m and _who(m.group(1)):
                cons.append(("last", _who(m.group(1)), None))
            m = _re.search(r"\b([a-z\u010d\u0107\u017e\u0161\u0111]{2,})\s+sjedi\s+odmah\s+desno\s+od\s+([a-z\u010d\u0107\u017e\u0161\u0111]{2,})", sl)
            if m and _who(m.group(1)) and _who(m.group(2)):
                cons.append(("right_of", _who(m.group(1)), _who(m.group(2))))
            m = _re.search(r"\b([a-z\u010d\u0107\u017e\u0161\u0111]{2,})\s+sjedi\s+odmah\s+lijevo\s+od\s+([a-z\u010d\u0107\u017e\u0161\u0111]{2,})", sl)
            if m and _who(m.group(1)) and _who(m.group(2)):
                cons.append(("left_of", _who(m.group(1)), _who(m.group(2))))
            m = _re.search(r"\b([a-z\u010d\u0107\u017e\u0161\u0111]{2,})\s+(?:nije|nisu)\s+susjed\w*\s+([a-z\u010d\u0107\u017e\u0161\u0111]{2,})", sl)
            if m and _who(m.group(1)) and _who(m.group(2)):
                cons.append(("not_adj", _who(m.group(1)), _who(m.group(2))))
            m = _re.search(r"\b([a-z\u010d\u0107\u017e\u0161\u0111]{2,})\s+(?:je|se\s+nalazi)\s+odmah\s+desno\s+od\s+([a-z\u010d\u0107\u017e\u0161\u0111]{2,})", sl)
            if m and _who(m.group(1)) and _who(m.group(2)) and ("right_of", _who(m.group(1)), _who(m.group(2))) not in cons:
                cons.append(("right_of", _who(m.group(1)), _who(m.group(2))))
        if len(cons) < 2:
            return None
        return cast, orig, cons
    except Exception:
        return None


def logic_ok(harness, seq, cons):
    h = harness
    n = len(seq)
    pos = {w: i for i, w in enumerate(seq)}
    for kind, a, b in cons:
        if kind == "first" and pos[a] != 0: return False
        if kind == "last" and pos[a] != n - 1: return False
        if kind == "mid" and (pos[a] == 0 or pos[a] == n - 1): return False
        if kind == "right_of" and pos[a] != pos[b] + 1: return False
        if kind == "left_of" and pos[a] != pos[b] - 1: return False
        if kind == "not_adj" and abs(pos[a] - pos[b]) == 1: return False
    return True


def logic_solve(harness, text):
    """LOGIC_SOLVE_V1: if there is EXACTLY ONE solution of the linear ordering, return it (names, original case)."""
    h = harness
    _logic_ok = h._logic_ok
    _logic_parse = h._logic_parse
    _orig_disp = h._orig_disp
    try:
        import itertools as _it
        _p = _logic_parse(text)
        if not _p:
            return None
        cast, orig, cons = _p
        sols = [perm for perm in _it.permutations(cast) if _logic_ok(perm, cons)]
        if len(sols) != 1:
            return None
        return [_orig_disp(orig, w) for w in sols[0]]
    except Exception:
        return None


def orig_disp(harness, orig, w):
    h = harness
    try:
        return orig.get(w, w.capitalize())
    except Exception:
        return w


def logic_det_verify(harness, text, say):
    """LOGIC_DET_V1: deterministic answer check for linear ordering (sitting in a row).
    Returns (True,'') / (False,reason) when it can reliably check, otherwise None."""
    h = harness
    _folda = h._folda
    _logic_who = h._logic_who
    _re = h._re
    try:
        raw = str(text or "")
        low = raw.lower()
        if not _re.search(r"\b(sjede|stoje|sjedi|stoji)\b", low):
            return None
        first = _re.split(r"[.!?]", raw, 1)[0]
        cast = []
        for m in _re.finditer(r"\b([A-Z\u010c\u0106\u017d\u0160\u0110][a-z\u010d\u0107\u017e\u0161\u0111]{2,})\b", first):
            w = _folda(m.group(1).lower())
            if w not in cast:
                cast.append(w)
        if len(cast) < 3 or len(cast) > 8:
            return None

        def _who(tok):
            return _logic_who(tok, cast)

        cons = []
        for sent in _re.split(r"[.!?]\s*", raw):
            sl = _folda(sent.lower())
            m = _re.search(r"\b([a-z\u010d\u0107\u017e\u0161\u0111]{2,})\s+je\s+(?:prvi|prva)\b", sl)
            if m and _who(m.group(1)):
                cons.append(("first", _who(m.group(1)), None))
            m = _re.search(r"\b([a-z\u010d\u0107\u017e\u0161\u0111]{2,})\s+(?:nije|nije\s+ni)\s+(?:prva|prvi)\s+ni\s+(?:zadnja|zadnji|posljednja|posljednji)", sl)
            if m and _who(m.group(1)):
                cons.append(("mid", _who(m.group(1)), None))
            m = _re.search(r"\b([a-z\u010d\u0107\u017e\u0161\u0111]{2,})\s+je\s+(?:zadnji|zadnja|posljednji|posljednja)\b", sl)
            if m and _who(m.group(1)):
                cons.append(("last", _who(m.group(1)), None))
            m = _re.search(r"\b([a-z\u010d\u0107\u017e\u0161\u0111]{2,})\s+sjedi\s+odmah\s+desno\s+od\s+([a-z\u010d\u0107\u017e\u0161\u0111]{2,})", sl)
            if m and _who(m.group(1)) and _who(m.group(2)):
                cons.append(("right_of", _who(m.group(1)), _who(m.group(2))))
            m = _re.search(r"\b([a-z\u010d\u0107\u017e\u0161\u0111]{2,})\s+sjedi\s+odmah\s+lijevo\s+od\s+([a-z\u010d\u0107\u017e\u0161\u0111]{2,})", sl)
            if m and _who(m.group(1)) and _who(m.group(2)):
                cons.append(("left_of", _who(m.group(1)), _who(m.group(2))))
            m = _re.search(r"\b([a-z\u010d\u0107\u017e\u0161\u0111]{2,})\s+(?:nije|nisu)\s+susjed\w*\s+([a-z\u010d\u0107\u017e\u0161\u0111]{2,})", sl)
            if m and _who(m.group(1)) and _who(m.group(2)):
                cons.append(("not_adj", _who(m.group(1)), _who(m.group(2))))
            m = _re.search(r"\b([a-z\u010d\u0107\u017e\u0161\u0111]{2,})\s+(?:je|se\s+nalazi)\s+odmah\s+desno\s+od\s+([a-z\u010d\u0107\u017e\u0161\u0111]{2,})", sl)
            if m and _who(m.group(1)) and _who(m.group(2)) and ("right_of", _who(m.group(1)), _who(m.group(2))) not in cons:
                cons.append(("right_of", _who(m.group(1)), _who(m.group(2))))
        if len(cons) < 2:
            return None
        seq = []
        for tok in _re.findall(r"[A-Za-z\u010d\u0107\u017e\u0161\u0111\u010c\u0106\u017d\u0160\u0110]+", str(say or "")):
            w = _who(tok)
            if w and w not in seq:
                seq.append(w)
        if len(seq) != len(cast):
            return None
        n = len(cast)
        pos = {w: i for i, w in enumerate(seq)}
        for kind, a, b in cons:
            if kind == "first" and pos[a] != 0:
                return False, "%s mora biti prvi, a u odgovoru je na poziciji %d" % (a, pos[a] + 1)
            if kind == "last" and pos[a] != n - 1:
                return False, "%s mora biti zadnji, a u odgovoru je na poziciji %d" % (a, pos[a] + 1)
            if kind == "mid" and (pos[a] == 0 or pos[a] == n - 1):
                return False, "%s ne smije biti prvi ni zadnji" % a
            if kind == "right_of" and pos[a] != pos[b] + 1:
                return False, "%s mora biti odmah desno od %s" % (a, b)
            if kind == "left_of" and pos[a] != pos[b] - 1:
                return False, "%s mora biti odmah lijevo od %s" % (a, b)
            if kind == "not_adj" and abs(pos[a] - pos[b]) == 1:
                return False, "%s ne smije biti susjed %s (u odgovoru jesu na %d i %d)" % (a, b, pos[a] + 1, pos[b] + 1)
        return True, ""
    except Exception:
        return None


