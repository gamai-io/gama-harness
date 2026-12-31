"""Extracted from gama_harness (gama_structured_shortcircuit); live harness context resolved at call time."""


def structured_shortcircuit(harness, text):
    """STRUCTURED_SHORTCIRCUIT_V1: sigurni deterministicki obrasci; sumnjivo -> None."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _agent_first = h._agent_first
    _cur_sid_now = h._cur_sid_now
    _fastpath_off = h._fastpath_off
    _get_cur_decision = h._get_cur_decision
    _re = h._re
    _sc_hit = h._sc_hit
    _sc_is_time_date = h._sc_is_time_date
    _sc_math_ok = h._sc_math_ok
    _sc_norm = h._sc_norm
    _sc_numeric_ok = h._sc_numeric_ok
    _sc_p10_continue = h._sc_p10_continue
    _sc_p11_file = h._sc_p11_file
    _sc_p12_doc = h._sc_p12_doc
    _sc_p1_screenshot = h._sc_p1_screenshot
    _sc_p2_open_app = h._sc_p2_open_app
    _sc_p3_status = h._sc_p3_status
    _sc_p4_capability = h._sc_p4_capability
    _sc_p5_news = h._sc_p5_news
    _sc_p6_greeting = h._sc_p6_greeting
    _sc_p8_math = h._sc_p8_math
    _sc_remember = h._sc_remember
    _sc_try_basic = h._sc_try_basic
    _sc_try_fleet = h._sc_try_fleet
    _sc_try_memory_search = h._sc_try_memory_search
    _sc_try_read_file = h._sc_try_read_file
    _sc_try_sql = h._sc_try_sql
    _sc_try_time_date = h._sc_try_time_date
    _turn_route = h._turn_route
    log = h.log
    os = h.os
    try:
        if _fastpath_off() and not _sc_is_time_date(text):
            return None
    except Exception:
        pass
    try:
        _rt = _turn_route(str(text or ""))
        if _rt.get("arity") == "compound":
            return None
    except Exception:
        pass
    try:
        if _agent_first() and not (_sc_numeric_ok(text) or _sc_math_ok(text) or _sc_is_time_date(text)):
            return None
    except Exception:
        pass
    try:
        if str(os.environ.get("GAMA_SHORTCIRCUIT", "1")).strip().lower() in ("0", "false", "off", "no"):
            return None
        _raw = str(text or "").strip()
        if not _raw or len(_raw) > 400:
            return None
        try:
            _dec = _get_cur_decision() or {}
            _tier = str(_dec.get("tier") or "").upper()
            if _tier in ("SEND", "IRREVERSIBLE"):
                return None
        except Exception:
            pass
        _t = _sc_norm(_raw)
        if not _t:
            return None
        try:
            _sid = str(_cur_sid_now() or _CUR_SID_V.get() or "")
        except Exception:
            _sid = ""
        for _fn in (_sc_try_basic, _sc_try_time_date, _sc_try_read_file, _sc_try_fleet,
                    _sc_try_memory_search, _sc_try_sql):
            try:
                _r = _fn(_raw)
            except Exception as _e:
                try:
                    log("STRUCTURED_SHORTCIRCUIT_V1 %s greska: %s" % (_fn.__name__, str(_e)[:120]), "warn")
                except Exception:
                    pass
                _r = None
            if isinstance(_r, dict) and _r.get("ok"):
                _sc_remember(_sid, _r.get("shortcircuit"), _t, _r)
                return _r
        if _agent_first():
            # SC_MATH_V1: cistu aritmetiku ipak rijesi deterministicki (0 tokena)
            if _sc_math_ok(_raw):
                try:
                    _mraw = _re.sub(r"^(?:samo\s+(?:broj|brojku|rezultat|cifru)|odgovori\s+(?:samo\s+)?"
                                    r"(?:brojem|brojkom|cifrom)|rezultat\s*:)\s*:?\s*", "", _raw.strip().lower())
                    _rm = _sc_p8_math(_sc_norm(_mraw), _mraw)
                except Exception:
                    _rm = None
                if isinstance(_rm, dict) and _rm.get("say"):
                    _outm = _sc_hit("math", _rm)
                    _sc_remember(_sid, "math", _t, _outm)
                    return _outm
            return None
        for _name, _fn in (("greeting", _sc_p6_greeting),
                           ("math", _sc_p8_math),
                           ("screenshot", _sc_p1_screenshot),
                           ("open_app", _sc_p2_open_app),
                           ("status", _sc_p3_status),
                           ("capability", _sc_p4_capability),
                           ("file_mail", _sc_p11_file),
                           ("news", _sc_p5_news),
                           ("make_doc", _sc_p12_doc),
                           ("continue_retry", _sc_p10_continue)):
            try:
                _r = _fn(_t, _raw)
            except Exception as _e:
                try:
                    log("STRUCTURED_SHORTCIRCUIT_V1 %s greska: %s" % (_name, str(_e)[:120]), "warn")
                except Exception:
                    pass
                _r = None
            if isinstance(_r, dict) and _r.get("ok", True) and (_r.get("say") or _r.get("file") or _r.get("text")):
                _name2 = _name
                if _name == "continue_retry" and _r.get("resumed"):
                    _name2 = _name
                _out = _sc_hit(_name2, _r)
                _sc_remember(_sid, _name2, _t, _out)
                return _out
        return None
    except Exception:
        return None


