"""Extracted from gama_harness (_coding_task_intent) into gama_core.agent.coding_task_intent; live harness context resolved at call time."""


def _coding_task_intent(harness, text):
    h = harness
    _CODING_TASK_RE = h._CODING_TASK_RE
    _folda = h._folda
    _re = h._re
    try:
        t = _folda(str(text or "").lower())
        if not t.strip():
            return False
        if _re.match(r"^\s*(objasni|kako\s+radi|za[sš]to|sta\s+je|\u0161ta\s+je|uporedi|razlika|defini[sš]i|document\s+the|explain|what\s+is|how\s+does|why\s+is|difference)\b", t):
            return False
        try:
            import gama_turnplan as _TPci
            _pc = _TPci.classify(str(text or ""))
            # CODING_INTENT_PLAN_FIRST_V2 (2026-12-15, live audit): no_write_strong EN design
            if (not _pc.get("allow_write")) and str(_pc.get("kind") or "") in (
                    "question", "compare", "research", "code_read"):
                return False
            if _pc.get("allow_write") and (_pc.get("kind") == "code_fix" or _pc.get("artifact") in ("app", "code")):
                return True
            if _pc.get("allow_write") is False:
                return False
            if str(_pc.get("kind") or "") == "action" and str(_pc.get("artifact") or "") in ("none", ""):
                return False  # CODING_INTENT_ACTION_NONE_V1 (CMP3 M11): "samo izračunaj output" nije coding zadatak
        except Exception:
            pass
        return bool(_CODING_TASK_RE.search(t))
    except Exception:
        return False

