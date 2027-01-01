"""Extracted from gama_harness (gama_try_fast_pct); live harness context resolved at call time."""


def try_fast_pct(harness, text):
    h = harness
    _TL_FAST = h._TL_FAST
    _agent_first = h._agent_first
    try:
        if _agent_first():
            return None
        if getattr(_TL_FAST, "off", None) not in (None, False, 0):
            return None
    except Exception:
        pass
    try:
        import re as _rr
        from decimal import Decimal as _D, ROUND_HALF_UP as _RH
        t = text if isinstance(text, str) else str(text or "")
        if _rr.search(r"\bpdv\b", t, _rr.I):
            return None
        m = _rr.search(r"(\d+(?:[.,]\d+)?)\s*(?:%|posto|postotak|procenat|procenata|percent)\s*od\s+([0-9][0-9.,]*)", t, _rr.I)
        if not m:
            return None
        _res = t[:m.start()] + " " + t[m.end():]
        if _rr.search(r"\d|[+\-*/]|\b(plus|dodaj\w*|minus|umanji\w*|puta|krat)\b", _res, _rr.I):
            return None
        def _n(x):
            x = str(x).strip().replace(" ", "")
            if x.count(",") and x.count("."):
                x = x.replace(".", "").replace(",", ".")
            elif x.count(".") and not x.count(","):
                if _rr.fullmatch(r"\d{1,3}(\.\d{3})+", x):
                    x = x.replace(".", "")          # 1.000 = hiljada
            elif x.count(",") and not x.count("."):
                if _rr.fullmatch(r"\d{1,3}(,\d{3})+", x):
                    x = x.replace(",", "")          # 1,000 = hiljada
                else:
                    x = x.replace(",", ".")
            return _D(x)
        pct = _n(m.group(1)); base = _n(m.group(2))
        if pct < 0 or base < 0:
            return None
        val = (base * pct / _D("100")).quantize(_D("0.01"), rounding=_RH)
        _lbl = (t[m.start():m.end()]).strip()
        return {"ok": True, "say": "%s = **%s**" % (_lbl, val), "steps": 1, "engine": "fast-pct",
                "trajectory": [{"tool": "pct_math", "ok": True, "args": {"pct": str(pct), "base": str(base)}}]}
    except Exception:
        return None


