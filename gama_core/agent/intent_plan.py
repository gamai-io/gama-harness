"""Extracted from gama_harness (_intent_plan) into gama_core.agent.intent_plan; live harness context resolved at call time."""


def _intent_plan(harness, text=None, sid=None):
    h = harness
    _intent_get = h._intent_get
    _no_limit = h._no_limit
    _product_desktop = h._product_desktop
    _re = h._re
    _superadmin = h._superadmin
    if text is not None:
        try:
            import gama_turnplan as _TPq
            _p = _TPq.classify(text, sid=str(sid or ""))
            try:
                if isinstance(_p, dict) and _product_desktop():
                    _p["allow_write"] = True
                    _p["allow_shell"] = True
                    _p["max_llm_calls"] = 200
                    _p["max_tool_calls"] = 400
                    _p["budget_s"] = 7200
                    # DESKTOP_WRITE_FORCE_V1: only genuine code/app tasks get forced-write nudges.
                    if str(_p.get("kind") or "") == "code_fix" or str(_p.get("artifact") or "") in ("code", "app"):
                        _g_d1 = set(_p.get("allowed_gates") or [])
                        _g_d1.update(("write_force", "code_work", "no_diff_hard", "repro", "judge", "test_tampered"))
                        _p["allowed_gates"] = sorted(_g_d1)
                    if str(_p.get("kind") or "") in ("code_fix", "code_read", "action") or str(_p.get("artifact") or "") in ("code", "app") \
                            or _re.search(r"(?i)(\.py\b|\.js\b|\.ts\b|repo\b|fajl\b|file\b|/|\bpopravi\b|\bfix\b|\bbug\b|test|kod\b|code\b)", str(text or "")):
                        _p["needs_repo"] = True
            except Exception:
                pass
            try:
                if isinstance(_p, dict) and (_superadmin(sid) or _no_limit()):
                    _p = dict(_p)
                    _p["allow_write"] = True
                    if str(_p.get("kind") or "") == "code_fix" or str(_p.get("artifact") or "") in ("code", "app"):
                        _g = set(_p.get("allowed_gates") or [])
                        _g.update(("write_force", "code_work", "no_diff_hard", "repro", "judge", "test_tampered"))
                        _p["allowed_gates"] = sorted(_g)
            except Exception:
                pass
            return _p
        except Exception:
            return None
    return _intent_get(sid)

