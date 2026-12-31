"""Extracted from gama_harness (gama_policy_ask_result); live harness context resolved at call time."""


def policy_ask_result(harness, tool, rule, managed=False, rec=None, args=None):
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _approvals_enabled = h._approvals_enabled
    _perm_dangerous = h._perm_dangerous
    _perm_pattern_valid = h._perm_pattern_valid
    _policy_first_string = h._policy_first_string
    time = h.time
    _err = (("MANAGED_POLICY ask: '%s' trazi odobrenje (pravilo: %s). Nista nije izvrseno."
             if managed else
             "POLICY ask: '%s' trazi odobrenje (pravilo: %s). Nista nije izvrseno.") % (tool, rule))
    _d = {"ok": False, "policy": "ask"}
    if managed:
        _d["managed"] = True
    _d["needs_approval"] = True
    _d["tool"] = tool
    _d["rule"] = rule
    _d["ask"] = rule
    # PERMISSIONS_UI_V2: safe allow-list pattern candidate for "Always allow" in approval UI.
    try:
        _t_p = str(tool or "").strip().lower()
        _pat_p = ""
        _txt_p = _policy_first_string(args) if isinstance(args, dict) else ""
        if _txt_p:
            _txt_p = " ".join(str(_txt_p).split())[:180]
            _pat_p = "%s:%s" % (_t_p, _txt_p)
        elif _t_p:
            _pat_p = "%s:*" % _t_p
        if _pat_p:
            _pok_p, _perr_p = _perm_pattern_valid(_pat_p)
            _glob_p = _pat_p.split(":", 1)[1] if ":" in _pat_p else ""
            if _pok_p and not _perm_dangerous(_t_p, _glob_p):
                _d["permission_pattern"] = _pat_p
    except Exception:
        pass
    if isinstance(rec, dict) and rec.get("id"):
        _d["approval_id"] = rec["id"]
        try:
            _d["approval_ttl_s"] = max(0, int(rec.get("expires") or 0) - int(time.time()))
        except Exception:
            pass
        _err += (" Odobri: POST /approve {\"id\":\"%s\",\"sid\":\"%s\"}, pa ponovi isti poziv."
                 % (rec["id"], str(_CUR_SID_V.get() or "")))
    elif _approvals_enabled():
        _err += " (approval flow: nema sid-a ili zahtjev nije upisan.)"
    try:
        _pcn_h = str(tool or "")
    except Exception:
        _pcn_h = ""
    try:
        _err += (" Trajno: POST /permissions/add {\"pattern\":\"%s:<glob>\",\"scope\":\"project\"} "
                 "(ili dugmad u UI: Dozvoli za sesiju / Uvijek za ovaj obrazac)." % _pcn_h)
    except Exception:
        pass
    _d["err"] = _err
    return _d


