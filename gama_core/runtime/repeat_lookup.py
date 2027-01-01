"""Extracted from gama_harness (_repeat_lookup) into gama_core.runtime.repeat_lookup; live harness context resolved at call time."""


def _repeat_lookup(harness, text, sid, ttl=None, policy=None):
    """Return the previous result for the same (text,sid) within the TTL, otherwise None."""
    h = harness
    _GATE_DESTR = h._GATE_DESTR
    _GATE_SEND = h._GATE_SEND
    _REPEAT_MEM = h._REPEAT_MEM
    _REPEAT_TTL = h._REPEAT_TTL
    _TOOLSPEC_TLS = h._TOOLSPEC_TLS
    _repeat_key = h._repeat_key
    _request_tools_policy = h._request_tools_policy
    _workdir_fp = h._workdir_fp
    os = h.os
    time = h.time
    try:
        # SHORT_NO_REPEAT_V1 (2026-10-21): kratki nastavci ("g", "ok", "da") zavise od konteksta -> NIKAD repeat.
        if len(str(text or "").strip()) < 12:
            return None
        try:
            if _GATE_DESTR.search(str(text)) or _GATE_SEND.search(str(text)):
                return None
        except Exception:
            pass
        e = _REPEAT_MEM.get(_repeat_key(text, sid))
        try:
            _mut_ttl = float(os.environ.get("GAMA_REPEAT_MUT_TTL", "12") or 12)
        except Exception:
            _mut_ttl = 12.0
        _is_mut = bool(e and len(e) >= 4 and e[3])
        _eff_ttl = min(float(ttl or _REPEAT_TTL), _mut_ttl) if _is_mut else float(ttl or _REPEAT_TTL)
        if e and (time.time() - e[0]) <= _eff_ttl and isinstance(e[1], dict):
            current_policy = policy if policy is not None else _request_tools_policy(getattr(_TOOLSPEC_TLS, "raw", None))
            stored_policy = e[4] if len(e) >= 5 else ("unrestricted",)
            if stored_policy != current_policy:
                return {"ok": False, "denied": "repeat_policy", "say": "Tool policy changed. The previous request may have already been executed; the result was not reused and the action was not repeated."}
            if len(e) >= 4 and not e[3]:
                try:
                    if e[2] != _workdir_fp(text):
                        return None
                except Exception:
                    pass
            _r = dict(e[1])
            if _is_mut:
                _age = int(max(0, time.time() - e[0]))
                try:
                    _r["cached"] = True
                    _r["cached_age_s"] = _age
                    if _r.get("say"):
                        _r["say"] = str(_r["say"]) + ("\n\n_(Rezultat od prije %d s — akcija NIJE "
                                                      "ponovljena. Reci „ponovi“ ako zelis novo "
                                                      "izvrsenje.)_" % _age)
                except Exception:
                    pass
            return _r
    except Exception:
        pass
    return None

