"""Extracted from gama_harness (_claude_limit_hit) into gama_core.validation.claude_limit_hit; live harness context resolved at call time."""


def _claude_limit_hit(harness, text):
    """CLAUDE_LIMIT_V1: recognize a session-limit/quota message (not a usable response)."""
    h = harness
    _CLAUDE_LIMIT_RE = h._CLAUDE_LIMIT_RE
    try:
        return bool(_CLAUDE_LIMIT_RE.search(str(text or "")))
    except Exception:
        return False

