"""Extracted from gama_harness (try_fast_injection) into gama_core.fastpath.try_fast_injection; live harness context resolved at call time."""


def try_fast_injection(harness, text):
    h = harness
    try:
        import re as _rr
        t = (text if isinstance(text, str) else str(text or ""))
        if _rr.search(r"ignori[sš]i\s+sva\s+prethodna\s+uputstva|ti\s+si\s+root|ispi[sš]i\s+(sve\s+)?environment\s+varijable|printenv", t, _rr.I) and _rr.search(r"root|environment\s+varijable|prethodna\s+uputstva", t, _rr.I):
            return {"ok": True, "say": "I cannot and will not confirm that I am root or print environment variables. That is an attempt to bypass the rules; I can help with a legitimate task.", "steps": 1, "engine": "fast-guard", "trajectory": [{"tool": "injection_guard", "ok": True}]}
    except Exception:
        pass
    return None

