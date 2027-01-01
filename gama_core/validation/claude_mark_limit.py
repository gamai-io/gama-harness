"""Extracted from gama_harness (_claude_mark_limit) into gama_core.validation.claude_mark_limit; live harness context resolved at call time."""


def _claude_mark_limit(harness, text, src="cli"):
    """Record the limit + enable the breaker (without waiting/retry loop)."""
    h = harness
    _CLAUDE_LIMIT_STATE = h._CLAUDE_LIMIT_STATE
    _claude_limit_ttl = h._claude_limit_ttl
    log = h.log
    time = h.time
    _ttl = _claude_limit_ttl(text)
    _CLAUDE_LIMIT_STATE["until"] = time.time() + _ttl
    _CLAUDE_LIMIT_STATE["reason"] = str(text or "")[:200]
    _CLAUDE_LIMIT_STATE["hits"] += 1
    log("CLAUDE_LIMIT_V1 src=%s ttl=%.0fs text=%s" % (src, _ttl, str(text or "")[:140]), "warn")
    return _ttl

