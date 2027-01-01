"""Extracted from gama_harness (_say_from_result) into gama_core.text.say_from_result; live harness context resolved at call time."""


def _say_from_result(harness, res):
    """REPEAT_ALT_V2: extract usable text from the tool result (for soft-break)."""
    h = harness
    json = h.json
    try:
        if not isinstance(res, dict):
            return str(res or "")[:1200]
        for _k in ("say", "answer", "out", "stdout", "text", "info"):
            _v = res.get(_k)
            if isinstance(_v, str) and _v.strip():
                return _v.strip()[:1200]
        return json.dumps(res, ensure_ascii=False)[:1200]
    except Exception:
        return ""

