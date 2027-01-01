"""Extracted from gama_harness (_ctx_dependent) into gama_core.tools.ctx_dependent; live harness context resolved at call time."""


def _ctx_dependent(harness, text, sid=None):
    """CTX_DEPENDENT_V1 (2026-11-27): the question refers to the PREVIOUS answer
    ("which is third on your list?", "and why is it better?", "the one above").

    Such questions must NOT go into deterministic knowledge/explain shortcuts (they have no history)
    — they go to the agent/window with session history.
    """
    h = harness
    _re = h._re
    _sess_deque = h._sess_deque
    try:
        t = str(text or "").strip()
        if not t:
            return False
        try:
            _h = list(_sess_deque(sid)) if sid else []
        except Exception:
            _h = []
        _has_prev = any(str(m.get("role") or "") == "assistant" for m in _h[-6:])
        if not _has_prev:
            return False
        _deic = _re.search(r"(?i)\b(tvoj\w*|tvojoj|tvoje|gore|gornj\w*|prethodn\w*|prosl\w*|"
                           r"taj|ta|to|toga|onaj|onog|ista|isto|isti|prvi|drugi|tre[c\u0107]\w*|"
                           r"cetvrti|\u010detvrti|peti|zadnj\w*|posljednj\w*|nastavi|i onda|a zasto|"
                           r"a za\u0161to|na listi|s liste|iz liste)\b", t)
        if _deic:
            return True
        return len(t) < 35
    except Exception:
        return False

