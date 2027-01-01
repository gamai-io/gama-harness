"""Extracted from gama_harness (_is_code_task) into gama_core.agent.is_code_task; live harness context resolved at call time."""


def _is_code_task(harness, text):
    h = harness
    _CHAT_NO_TOOL_RE = h._CHAT_NO_TOOL_RE
    _CHAT_ONLY_RE = h._CHAT_ONLY_RE
    _CODE_ASKS_PROSE_RE = h._CODE_ASKS_PROSE_RE
    _CODE_HARD_RE = h._CODE_HARD_RE
    _CODE_PROSE_RE = h._CODE_PROSE_RE
    _CODE_TASK_RE = h._CODE_TASK_RE
    _is_multistep = h._is_multistep
    try:
        t = str(text or "")
        try:
            import gama_turnplan as _TPi
            _pi = _TPi.classify(t)
            if _pi.get("allow_write") and (_pi.get("artifact") in ("app", "code") or _pi.get("kind") == "code_fix"):
                return True
            if _pi.get("kind") in ("question", "compare", "research") and _pi.get("artifact") not in ("app", "code"):
                return False
        except Exception:
            pass
        if _CHAT_NO_TOOL_RE.search(t) or (_CHAT_ONLY_RE.search(t) and len(t.strip()) <= 160):
            return False  # CODE_NOT_CHAT_V1
        if _CODE_ASKS_PROSE_RE.search(t):
            return False
        if _is_multistep(t):
            return False  # CODE_MULTISTEP_V1: vise zavisnih koraka -> agent loop (price se ne smije gubit)
        if not _CODE_TASK_RE.search(t):
            return False
        if _CODE_PROSE_RE.search(t):
            return False
        return bool(_CODE_HARD_RE.search(t))
    except Exception:
        return False

