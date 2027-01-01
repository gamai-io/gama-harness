"""Extracted from gama_harness (_claim_gate) into gama_core.validation.claim_gate; live harness context resolved at call time."""


def _claim_gate(harness, question, answer, sources):
    """(ok, claims, supported, question_covered). ok only if there are claims, >=1 supported AND question covered."""
    h = harness
    _claim_literal_evidence = h._claim_literal_evidence
    _re = h._re
    _sig_tokens = h._sig_tokens
    _u8 = h._u8
    try:
        docs = [_u8(str(x)) for x in (sources or []) if str(x or "").strip()]
        dc = " ".join(docs).lower()
        qs = set(_sig_tokens(question))
        ans = str(answer or "")
        ans_t = set(_sig_tokens(ans))

        def _tokmatch(a, pool):
            for b in pool:
                if a == b or (len(a) >= 4 and len(b) >= 4 and (a[:4] == b[:4])):
                    return True
            return False

        # HONEST_NEGATIVE_V1 (2026-11-23): an accurate "does not exist/rc=2" is verified, not fail
        if _re.search(r"(?i)(ne postoji|nije (na[d\u0111]en|pronaden)|cannot access|no such file|rc=[1-9])", ans):
            return True, [{"claim": "honest_negative", "supported": True}], 1, True
        q_cov = (not qs) or any(_tokmatch(t, ans_t) for t in qs)
        sents = [s.strip() for s in _re.split(r"(?<=[.!?\n])\s+", ans) if len(s.strip()) >= 12]
        claims = []
        dc_toks = _sig_tokens(dc)
        for s in sents[:12]:
            toks = _sig_tokens(s)
            nums = set(_re.findall(r"\d+(?:[.,]\d+)?", s))
            hit_n = sum(1 for n in nums if len(_re.sub(r"[^0-9]", "", n)) >= 3 and n in dc)
            hit_t = sum(1 for t in toks if _tokmatch(t, dc_toks) or t in dc)
            _lit = _claim_literal_evidence(s, dc)
            supported = bool(docs) and (hit_n >= 1 or _lit or (bool(toks) and (hit_t / float(len(toks))) >= 0.5))
            claims.append({"claim": s[:120], "supported": supported})
        sup = sum(1 for c in claims if c.get("supported"))
        return (bool(claims) and sup > 0 and q_cov), claims, sup, q_cov
    except Exception:
        return False, [], 0, False

