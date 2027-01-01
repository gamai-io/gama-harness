"""Extracted from gama_harness (gama_sc_p8_math); live harness context resolved at call time."""


def sc_p8_math(harness, t, raw=None):
    h = harness
    _SC_P8_EXPR_RE = h._SC_P8_EXPR_RE
    _SC_P8_PCT_RE = h._SC_P8_PCT_RE
    _is_code_task = h._is_code_task
    _re = h._re
    _sc_call = h._sc_call
    _sc_math_ok = h._sc_math_ok
    math_answer = h.math_answer
    try:
        if _is_code_task(raw or t):
            return None
    except Exception:
        pass
    _t = str(t or "").strip().rstrip("?!. ")
    if not _re.search(r"\d", _t):
        return None
    if _SC_P8_PCT_RE.search(_t) or _re.match(r"^(?:koliko\s+je|izracunaj|sracunaj)\b", _t):
        try:
            _r = math_answer(raw or _t)
        except Exception:
            _r = None
        if isinstance(_r, dict) and _r.get("ok") and _r.get("say"):
            return {"say": _r.get("say"), "engine_math": _r.get("fastpath")}
    if _re.search(r"\bpdv\b", _t) and not _SC_P8_PCT_RE.search(_t):
        _nums = _re.findall(r"\d+(?:[.,]\d+)?", _t)
        if _nums:
            try:
                from decimal import Decimal as _D, ROUND_HALF_UP as _RH
                _pm = _re.search(r"(\d+(?:[.,]\d+)?)\s*%", _t)
                if _pm:
                    _rate = _D(_pm.group(1).replace(",", "."))
                    _base = _D([n for n in _nums if n != _pm.group(1)][0].replace(",", "."))
                else:
                    _base = _D(_nums[0].replace(",", "."))
                    _rate = _D(_nums[-1].replace(",", ".")) if len(_nums) > 1 else _D("17")
                _val = (_base * (_D(1) + _rate / _D(100))).quantize(_D("0.01"), rounding=_RH)
                return {"say": "%s + PDV %s%% = **%s**" % (_base, _rate, _val), "engine_math": "pdv"}
            except Exception:
                pass
    _expr_try = _t
    try:  # SC_MATH_V1: "koliko je 2+2" -> "2+2" (prefix must not block safe_calc)
        if _sc_math_ok(raw or _t):
            _expr_try = _re.sub(r"^(?:koliko\s+je|izracunaj|sracunaj|koliko)\s+", "", _t.lower())
    except Exception:
        _expr_try = _t
    if _SC_P8_EXPR_RE.fullmatch(_expr_try) and _re.search(r"[+\-*/%x]", _expr_try):
        _expr = _expr_try.replace("x", "*").replace("×", "*").replace(",", ".")
        try:
            _r = _sc_call("safe_calc", {"expr": _expr})
        except Exception:
            _r = None
        if isinstance(_r, dict) and _r.get("ok") and _r.get("value") is not None:
            return {"say": "%s = **%s**" % (_t, _r.get("value")), "engine_math": "safe_calc"}
    return None


