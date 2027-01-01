"""Extracted from gama_harness (gama_intent_set); live harness context resolved at call time."""


def intent_set(harness, text, sid=None):
    h = harness
    _INTENT_BY_SID = h._INTENT_BY_SID
    _INTENT_BY_SID_ORDER = h._INTENT_BY_SID_ORDER
    _INTENT_TLS = h._INTENT_TLS
    _LOOP_GUARD = h._LOOP_GUARD
    _REP_G = h._REP_G
    _intent_llm_call = h._intent_llm_call
    _no_limit = h._no_limit
    _product_desktop = h._product_desktop
    _re = h._re
    _superadmin = h._superadmin
    log = h.log
    try:
        import gama_turnplan as _TP
        _p = None
        try:  # LLM_JSON_INTENT_V1: flag OFF -> uopce se ne zove LLM
            if _TP._intent_llm_enabled():
                _p = _TP.classify_with_llm(text, _intent_llm_call, sid=str(sid or ""))
        except Exception:
            _p = None
        if _p is None:
            _p = _TP.classify(text, sid=str(sid or ""))
        try:
            if isinstance(_p, dict) and "_turnplan_allow_write" not in _p:
                _p["_turnplan_allow_write"] = bool(_p.get("allow_write"))
        except Exception:
            pass
        try:  # SUPERADMIN_PLAN_OVERRIDE_V1: nista read-only za superadmin/all-access
            if isinstance(_p, dict) and (_superadmin(sid) or _no_limit()):
                _p["allow_write"] = True
                # -> the requested change in the repo and a wrong answer.
                if str(_p.get("kind") or "") == "code_fix" or str(_p.get("artifact") or "") in ("code", "app"):
                    _g = set(_p.get("allowed_gates") or [])
                    _g.update(("write_force", "code_work", "no_diff_hard", "repro", "judge", "test_tampered"))
                    _p["allowed_gates"] = sorted(_g)
        except Exception:
            pass
        try:
            if _product_desktop():
                # DESKTOP_OPEN_V1: no regex intent gate; permission mode/rules decide.
                if isinstance(_p, dict) and "_turnplan_allow_write" not in _p:
                    _p["_turnplan_allow_write"] = bool(_p.get("allow_write"))
                _p["allow_write"] = True
                _p["allow_shell"] = True
                _p["max_llm_calls"] = 200
                _p["max_tool_calls"] = 400
                _p["budget_s"] = 7200
                # DESKTOP_WRITE_FORCE_V1: desktop allows writes by permission mode, but write_force
                # nudges (edit after reading) apply only to genuine code/app tasks, never research.
                if str(_p.get("kind") or "") == "code_fix" or str(_p.get("artifact") or "") in ("code", "app"):
                    _g_d0 = set(_p.get("allowed_gates") or [])
                    _g_d0.update(("write_force", "code_work", "no_diff_hard", "repro", "judge", "test_tampered"))
                    _p["allowed_gates"] = sorted(_g_d0)
                if str(_p.get("kind") or "") in ("code_fix", "code_read", "action") or str(_p.get("artifact") or "") in ("code", "app")                         or _re.search(r"(?i)(\.py\b|\.js\b|\.ts\b|repo\b|fajl\b|file\b|/|\bpopravi\b|\bfix\b|\bbug\b|test|kod\b|code\b)", str(text or "")):
                    _p["needs_repo"] = True
        except Exception:
            pass
        try:
            _sid_r = str(sid or "")
            if _sid_r:
                for _k in [k for k in list(_REP_G.keys()) if str(k).startswith("rep:" + _sid_r + "|")]:
                    _REP_G.pop(_k, None)
                _LOOP_GUARD.pop(_sid_r, None)
        except Exception:
            pass
        _p["_text"] = str(text or "")[:500]
        _p["_sid"] = str(sid or "")[:80]
        _INTENT_TLS.plan = _p
        try:  # INTENT_BY_SID_V1: gate-ovi u drugim threadovima (worker) nadju plan po sid-u
            if sid:
                _s = str(sid)[:80]
                if _s not in _INTENT_BY_SID:
                    _INTENT_BY_SID_ORDER.append(_s)
                    if len(_INTENT_BY_SID_ORDER) > 512:
                        _old = _INTENT_BY_SID_ORDER.pop(0)
                        _INTENT_BY_SID.pop(_old, None)
                _INTENT_BY_SID[_s] = _p
        except Exception:
            pass
        try:
            log("INTENT_V1 kind=%s allow_write=%s artifact=%s lang=%s needs_repo=%s gates=%s budget=%ss why=%s sid=%s" % (
                _p.get("kind"), _p.get("allow_write"), _p.get("artifact"), _p.get("lang"),
                _p.get("needs_repo"), ",".join(_p.get("allowed_gates") or []) or "-",
                _p.get("budget_s"), _p.get("why"), str(sid or "")[:40]))
        except Exception:
            pass
        return _p
    except Exception:
        _INTENT_TLS.plan = None
        return None


