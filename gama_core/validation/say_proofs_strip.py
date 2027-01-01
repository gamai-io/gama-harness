"""Extracted from gama_harness (_say_proofs_strip) into gama_core.validation.say_proofs_strip; live harness context resolved at call time."""


def _say_proofs_strip(harness, _t):
    """SAY_PROOF_CLEAN_V1: strips tails like 'Proof: {ok:true...}, receipt ab12 (chain seq 3, signed)'.
    The tail is deleted ONLY if it contains proof-noise and is not too large, so real content is not lost."""
    h = harness
    _PROOF_LABEL_RE = h._PROOF_LABEL_RE
    _PROOF_NOISE_TOK = h._PROOF_NOISE_TOK
    _re = h._re
    try:
        _x = str(_t or "")
        for _ in range(3):
            _m = _PROOF_LABEL_RE.search(_x)
            if not _m:
                break
            _tail = _m.group(0)
            _low = _tail.lower()
            _noisy = any(_n in _low for _n in _PROOF_NOISE_TOK) or _tail.count("{") >= 1
            if _noisy and len(_tail) <= 800:
                _x = _x[:_m.start()].rstrip()
                continue
            break
        _x = _re.sub(r"(?i)[ \t,;(]*receipt[ \t]*`?[0-9a-f]{4,}`?[^.\n]{0,80}", " ", _x)
        _x = _re.sub(r"(?i)[ \t,;(]*chain[ \t]+seq[ \t]*[0-9]+[^.\n]{0,40}", " ", _x)
        _x = _re.sub(r"(?i)[ \t,;(]*potpisan[^.\n]{0,40}", " ", _x)
        _x = _re.sub(r"[ \t]{2,}", " ", _x)
        _x = _re.sub(r"[ \t]+([,.;:)])(?=[ \t\n]|$)", r"\1", _x)
        _x = _re.sub(r"\n{3,}", "\n\n", _x).strip()
        _x = _x.rstrip(",;: ") or _x
        if len(_x) < 12 and len(str(_t or "")) > len(_x) + 20:
            return str(_t)
        return _x
    except Exception:
        return _t

