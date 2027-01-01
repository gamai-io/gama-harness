"""Extracted from gama_harness (_intent_allows) into gama_core.agent.intent_allows; live harness context resolved at call time."""


def _intent_allows(harness, gate, text=None, sid=None):
    """May the gate act? INTENT_LAYER_V1: no plan -> from text; no text -> sid's last plan."""
    h = harness
    _code_like = h._code_like
    _cur_sid_any = h._cur_sid_any
    _intent_get = h._intent_get
    _intent_plan = h._intent_plan
    _no_limit = h._no_limit
    _product_desktop = h._product_desktop
    _superadmin = h._superadmin
    try:
        if _superadmin(sid) or _no_limit():
            # WRITE_FORCE_INTENT_V1: privilege allows writes, but must not force writes on a
            # research/question prompt. Respect the classified plan's allowed_gates.
            _psa = _intent_plan(text=text, sid=sid) or _intent_get(sid)
            if not _psa:
                return True
            return gate in (_psa.get("allowed_gates") or [])
        if _product_desktop() and gate == "write_force":
            _ppd = _intent_plan(text=text, sid=sid) or _intent_get(sid)
            if not _ppd:
                return True
            return gate in (_ppd.get("allowed_gates") or [])
        if _product_desktop() and gate == "code_work":
            _pdc = _intent_plan(text=text, sid=sid) or _intent_get(sid)
            if _pdc and (str(_pdc.get("kind") or "") in ("code_fix", "code_read", "action")
                         or str(_pdc.get("artifact") or "") in ("code", "app")
                         or bool(_pdc.get("needs_repo"))):
                return True
            return bool(_code_like(text or ""))
        _p = _intent_plan(text=text, sid=sid)
        if not _p:
            _p = _intent_get(sid)
        if not _p:
            try:
                _p = _intent_get(str(_cur_sid_any() or ""))
            except Exception:
                _p = None
        if not _p:
            return True
        return gate in (_p.get("allowed_gates") or [])
    except Exception:
        return True

