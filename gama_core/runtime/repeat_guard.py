"""Extracted from gama_harness (_repeat_guard) into gama_core.runtime.repeat_guard; live harness context resolved at call time."""


def _repeat_guard(harness, text, sid, out, policy=None):
    """Idempotent repeat guard: if a previous outcome exists <90s -> return it (don't change out).
    If none -> remember this outcome and return out. NEVER calls run_agent."""
    h = harness
    _repeat_bypass = h._repeat_bypass
    _repeat_lookup = h._repeat_lookup
    _repeat_store = h._repeat_store
    try:
        if _repeat_bypass(text):
            _repeat_store(text, sid, out, policy=policy)
            return out
        prev = _repeat_lookup(text, sid, policy=policy)
        if prev is not None:
            try:
                if prev.get('denied') == 'repeat_policy' or prev.get('ok') is True or out.get('ok') is not True:
                    return prev
            except Exception:
                return prev
        _repeat_store(text, sid, out, policy=policy)
    except Exception:
        pass
    return out

