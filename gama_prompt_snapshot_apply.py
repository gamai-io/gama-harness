"""Extracted from gama_harness (gama_prompt_snapshot_apply); live harness context resolved at call time."""


def prompt_snapshot_apply(harness, messages, tools=None, sid=None, model=""):
    """PROMPT_SNAPSHOT_V1: keep the first-seen system prefix stable per session.

    Applied only at the main agent loop call sites (not auxiliary llm_chat calls).
    """
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _PLAN_MODE_V = h._PLAN_MODE_V
    _model_canonical = h._model_canonical
    _profile = h._profile
    _rules_load = h._rules_load
    _tool_mode_current = h._tool_mode_current
    os = h.os
    try:
        import gama_prompt_prefix as _PPS
        _sid = str(sid if sid is not None else (_CUR_SID_V.get() or ""))
        if not _sid:
            return messages
        try:
            _tm = _tool_mode_current(model)
        except Exception:
            _tm = ""
        try:
            _pf = _profile()
        except Exception:
            _pf = ""
        try:
            _md = str(model or _model_canonical() or "")
        except Exception:
            _md = str(model or "")
        try:
            import gama_permission_modes as _PMs
            _pm = str(_PMs.current_mode(_sid) or "")
        except Exception:
            _pm = ""
        try:
            _cwd = os.getcwd()
        except Exception:
            _cwd = ""
        try:
            import hashlib as _hl
            _rt = str((_rules_load() or {}).get("text") or "")
            _rh = _hl.sha256(_rt.encode("utf-8", "replace")).hexdigest()[:12]
        except Exception:
            _rh = ""
        try:
            _plm = str(_PLAN_MODE_V.get() or "")
        except Exception:
            _plm = ""
        _ctx = "|".join([_md, str(_tm or ""), str(_pf or ""), _pm, _cwd, _rh, _plm])
        _out, _info = _PPS.apply_snapshot(_sid, messages, tools=tools, context_key=_ctx)
        return _out if isinstance(_out, list) else messages
    except Exception:
        return messages


