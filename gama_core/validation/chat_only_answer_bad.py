"""Extracted from gama_harness (_chat_only_answer_bad) into gama_core.validation.chat_only_answer_bad; live harness context resolved at call time."""


def _chat_only_answer_bad(harness, say):
    h = harness
    _CHAT_BAD_RE = h._CHAT_BAD_RE
    try:
        t = str(say or "").strip()
        if not t:
            return True
        return bool(_CHAT_BAD_RE.search(t))
    except Exception:
        return False

