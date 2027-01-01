"""Extracted from gama_harness (_chat_sys_prompt) into gama_core.text.chat_sys_prompt; live harness context resolved at call time."""


def _chat_sys_prompt(harness, text=""):
    h = harness
    PRODUCT_SYSTEM_PROMPT = h.PRODUCT_SYSTEM_PROMPT
    _CHAT_SYS_PROMPT = h._CHAT_SYS_PROMPT
    _CUR_SID_V = h._CUR_SID_V
    _external_profile = h._external_profile
    _memory_context = h._memory_context
    _sys_prompt_base = h._sys_prompt_base
    try:
        if _external_profile():
            try:
                return _sys_prompt_base()
            except Exception:
                return PRODUCT_SYSTEM_PROMPT
        _ctx_rule = ("\n\nPRAVILO KONTEKSTA: Podaci koje je korisnik dao U OVOJ SESIJI (sifre, imena, brojevi,"
                     " 'zapamti X', odluke) su VAZECI — koristi ih tacno i ne odbijaj sa 'ne znam' ako su u historiji."
                     " Tek ako podatka nema ni u historiji ni u memoriji, reci da nemas.")
        _out = _CHAT_SYS_PROMPT + _ctx_rule + _memory_context(text)
        try:
            import gama_lang as _GLc
            _s = ""
            try:
                _s = str(_CUR_SID_V.get() or "")
            except Exception:
                _s = ""
            _lg = _GLc.detect(str(text or ""), sid=_s).get("lang") or "bs"
            _out = _out + "\n" + _GLc.lock(_lg)
        except Exception:
            pass
        return _out
    except Exception:
        return _CHAT_SYS_PROMPT

