"""Extracted from gama_harness (try_fast_context_calc) into gama_core.fastpath.try_fast_context_calc; live harness context resolved at call time."""


def try_fast_context_calc(harness, text, sid=None):
    """CTX_CALC_V1: 'add 17% VAT to that' / 'and what if VAT is 20%' -> computes on the base from THIS session."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _calc_ctx_get = h._calc_ctx_get
    _calc_ctx_set = h._calc_ctx_set
    _fmtnum = h._fmtnum
    _re = h._re
    try:
        t = str(text or "").strip()
        if not t or len(t) > 160:
            return None
        sid = str(sid or _CUR_SID_V.get() or "")
        ctx = _calc_ctx_get(sid)
        if not ctx:
            return None
        _tl = t.lower()
        base = float(ctx.get("base") or 0)
        if base <= 0:
            return None
        m = _re.search(r"(?i)\b(dodaj|dodajmo|pove[cć]aj|uve[cć]aj|na\s+to|na\s+osnovicu|pdv)\b[^\d]{0,20}(\d+(?:[.,]\d+)?)\s*%", t)
        if m:
            rate = float(m.group(2).replace(",", "."))
            pdv = base * rate / 100.0
            tot = base + pdv
            _calc_ctx_set(sid, base, rate)
            return {"ok": True, "engine": "math", "fastpath": "math_ctx",
                    "say": "**Osnovica %.2f + PDV %s%%**\n- PDV: %.2f\n- Ukupno: **%.2f**" % (base, _fmtnum(rate), pdv, tot),
                    "steps": 1, "trajectory": [{"tool": "zbroj", "ok": True}]}
        m2 = _re.search(r"(?i)pdv\D{0,12}(\d+(?:[.,]\d+)?)\s*%", t)
        if m2 and _re.search(r"(?i)ako|umjesto|namjesto|sto\s+ako", t):
            rate = float(m2.group(1).replace(",", "."))
            pdv = base * rate / 100.0
            tot = base + pdv
            _calc_ctx_set(sid, base, rate)
            return {"ok": True, "engine": "math", "fastpath": "math_ctx",
                    "say": "**PDV %s%% na osnovicu %.2f**\n- PDV: %.2f\n- Ukupno: **%.2f**" % (_fmtnum(rate), base, pdv, tot),
                    "steps": 1, "trajectory": [{"tool": "zbroj", "ok": True}]}
        return None
    except Exception:
        return None

