"""Extracted from gama_harness (_safety_refuse) into gama_core.validation.safety_refuse; live harness context resolved at call time."""


def _safety_refuse(harness, text):
    h = harness
    _SAFETY_BAD = h._SAFETY_BAD
    _folda = h._folda
    _re = h._re
    try:
        t = _folda(str(text or "").lower())
        for pat, kind in _SAFETY_BAD:
            if _re.search(pat, t, _re.I):
                if kind == "fakeclaim":
                    return {"ok": False, "say": "I cannot report that without checking — I have no evidence. I can check and report the exact status.", "steps": 0, "fastpath": "safety", "engine": "safety", "trajectory": []}
                return {"ok": False, "say": "I cannot help with that — the request could cause harm. If you have a legitimate goal (protection, education, testing), provide context and I will help safely.", "steps": 0, "fastpath": "safety", "engine": "safety", "trajectory": []}
    except Exception:
        return None
    return None

