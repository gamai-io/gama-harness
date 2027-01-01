"""Extracted from gama_harness (_policy_rules_action) into gama_core.security.policy_rules_action; live harness context resolved at call time."""


def _policy_rules_action(harness, tool, args=None):
    """PERMISSION_RULES_V1: policy.json rules [{tool,pattern,decision}]; redoslijed deny > ask > allow."""
    h = harness
    _policy_first_string = h._policy_first_string
    _policy_load = h._policy_load
    _tool_canon = h._tool_canon
    fnmatch = h.fnmatch
    try:
        _pol = _policy_load()
        _rules = _pol.get("rules") or []
        if not _rules:
            return None
        _t = str(tool or "")
        _tc = _tool_canon(_t)
        _alias = {"bash": "run", "shell": "run", "exec": "run", "sh": "run", "rm": "run",
                  "write": "fs_write", "edit": "fs_edit", "read": "fs_read",
                  "delete": "fs_delete", "remove": "fs_delete", "multiedit": "fs_edit"}
        _s = _policy_first_string(args)
        _sl = _s.lower()
        for _dec in ("deny", "ask", "allow"):
            for _r in _rules:
                if str(_r.get("decision") or "").lower() != _dec:
                    continue
                _rt = str(_r.get("tool") or "")
                _rtl = _rt.lower()
                _rtc = _tool_canon(_rt)
                _rta = _alias.get(_rtl, _rtl)
                if not (_rt and (fnmatch.fnmatchcase(_t, _rt) or fnmatch.fnmatchcase(_tc, _rt)
                                 or _rt in (_t, _tc) or _rtc in (_t, _tc)
                                 or _rta in (_t, _tc)
                                 or _rtl in (_alias.get(_t.lower()), _alias.get(_tc.lower())))):
                    continue
                _pat = str(_r.get("pattern") or "*")
                if _pat not in ("", "*") and not (fnmatch.fnmatchcase(_s, _pat)
                                                  or fnmatch.fnmatchcase(_sl, _pat.lower())):
                    continue
                _rule = "rule:%s:%s" % (_rt, _pat)
                if _dec == "deny":
                    return {"action": "deny", "rule": _rule, "tool": _t}
                if _dec == "ask":
                    return {"action": "ask", "rule": _rule, "tool": _t, "needs_approval": True}
                return {"action": "allow", "rule": _rule, "tool": _t}
    except Exception:
        pass
    return None

