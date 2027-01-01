"""Extracted from gama_harness (math_answer) into gama_core.business.math_answer_direct; live harness context resolved at call time."""


def math_answer(harness, text):
    """MATH_EXACT_V1: deterministicki izracun (PDV/rabat/procenat/aritmetika). Uvijek tacno."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _calc_ctx_set = h._calc_ctx_set
    _math_answer_core = h._math_answer_core
    _re = h._re
    _r0 = _math_answer_core(text)
    try:
        if isinstance(_r0, dict) and _r0.get("ok"):
            _nums = _re.findall(r"\*\*([0-9]+(?:[.,][0-9]+)?)\*\*", str(_r0.get("say") or ""))
            if _nums:
                _calc_ctx_set(_CUR_SID_V.get(), float(_nums[-1].replace(",", ".")))
    except Exception:
        pass
    return _r0

