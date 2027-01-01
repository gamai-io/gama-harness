"""Extracted from gama_harness (_supervisor_call) into gama_core.runtime.supervisor_call; live harness context resolved at call time."""


def _supervisor_call(harness, prompt, timeout=20, model=None, max_tokens=256):
    """JEDAN jeftin LLM poziv -> tekst. Greska/vremenski rok -> "" (fail-open). Lako se mockuje u testu."""
    h = harness
    _llm_chat_core = h._llm_chat_core
    _model_override_get = h._model_override_get
    _sane_model = h._sane_model
    log = h.log
    os = h.os
    try:
        _ov_sup = None
        try:
            _ov_sup = _model_override_get()
        except Exception:
            _ov_sup = None
        _mdl = model or _ov_sup or str(os.environ.get("GAMA_SUPERVISOR_MODEL") or "deepseek/deepseek-flash")
        _mdl_use = str(_mdl) if (_ov_sup and str(_mdl) == str(_ov_sup)) else _sane_model(_mdl)
        _msgs = [{"role": "system",
                  "content": ("Ti si strogi supervizor. Odgovori ISKLJUCIVO jednim JSON objektom: "
                              '{"verdict":"done|continue|blocked","reason":"<=20 rijeci","next":"<=30 rijeci"}. '
                              "done = zadatak je zaista zavrsen sa dokazom; continue = ima jos posla koji se "
                              "moze uraditi sada; blocked = ne moze se dovrsiti bez covjeka/okruzenja. Bez teksta.")},
                 {"role": "user", "content": str(prompt or "")[:3000]}]
        _r = _llm_chat_core(_msgs, model=_mdl_use, timeout=float(timeout), temperature=0.0)
        if not isinstance(_r, dict) or not _r.get("ok"):
            return ""
        _txt = str((_r.get("message") or {}).get("content") or "").strip()
        return _txt[:4000]
    except Exception as _e:
        log("SUPERVISOR_V1 call greska: %s" % str(_e)[:140], "warn")
        return ""

