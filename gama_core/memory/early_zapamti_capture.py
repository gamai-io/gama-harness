"""Extracted from gama_harness (_early_zapamti_capture) into gama_core.memory.early_zapamti_capture; live harness context resolved at call time."""


def _early_zapamti_capture(harness, text, sid):
    """EARLY_ZAPAMTI_CAPTURE_V1 (2026-12-14, audit AUD2: "Remember ... and tell me 10% of 500" skipped the memory write
    via the pct/math shortcircuit -> address lost). Captures 'remember' before
    the shortcircuit, writes a sid fact (+ global fact for owner without 'in this session'). Does not change the flow."""
    h = harness
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _PUBMEM = h._PUBMEM
    _cwd_effective = h._cwd_effective
    _external_profile = h._external_profile
    _global_fact_add = h._global_fact_add
    _global_fact_get = h._global_fact_get
    _is_owner_token = h._is_owner_token
    _owner_active = h._owner_active
    _re = h._re
    _sid_fact_add = h._sid_fact_add
    _sid_fact_get = h._sid_fact_get
    os = h.os
    try:
        if _external_profile():
            if _PUBMEM is not None:
                _PUBMEM.process_user_text(str(text or ""), sid=str(sid or ""), project=(_cwd_effective() or os.getcwd()))
            return
        _t = str(text or "")
        _m = _re.search(r"(?i)\b(?:zapamti|zapisi|zabiljezi|memorisi|upamti)\b(?:\s+mi)?"
                        r"(?:\s+u\s+memoriju)?\s*[:\-]?\s+(.+)$", _t)
        if not _m:
            return
        _f = _m.group(1).strip()
        _m2 = _re.search(r"(?i)\s*,?\s+i\s+(?:onda\s+)?(?:mi\s+)?(?:reci|kazi|izracunaj|izra[c\u010d]unaj|"
                         r"pokazi|poka[z\u017e]i|daj|odgovori|izlistaj|napravi|popravi|pokreni)\b", _f)
        if _m2:
            _f = _f[:_m2.start()].strip(" ,;:-")
        _f = _f[:480].strip()
        if len(_f) < 3:
            return
        _sid0 = str(sid or "")
        if not _sid0:
            return
        try:
            if _f not in (_sid_fact_get(_sid0) or []):
                _sid_fact_add(_sid0, _f)
        except Exception:
            pass
        try:
            _sess_only = bool(_re.search(r"(?i)(u\s+ovoj\s+sesiji|ovoj\s+sesiji|u\s+ovom\s+razgovoru|"
                                         r"samo\s+ovdje|samo\s+ovde|za\s+ovu\s+sesiju)", _t))
            _is_own0 = False
            try:
                _is_own0 = bool(_owner_active()) or bool(_is_owner_token(_CUR_TOKEN_V.get()))
            except Exception:
                _is_own0 = False
            if (not _sess_only) and _is_own0:
                if _f not in _global_fact_get():
                    _global_fact_add(_f)
        except Exception:
            pass
    except Exception:
        pass

