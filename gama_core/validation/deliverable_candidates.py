"""Extracted from gama_harness (_deliverable_candidates) into gama_core.validation.deliverable_candidates; live harness context resolved at call time."""


def _deliverable_candidates(harness, text):
    """Extract output file paths from the request (same rules as _deliverable_missing)."""
    h = harness
    _re = h._re
    try:
        _t = str(text or "")
        _c = []
        for m in _re.finditer(r"(?<![\w.-])((?:/?(?:[\w.-]+/)+[\w.-]+)\.(?:py|ifc|json|csv|xlsx|docx|pdf|md|txt|yaml|yml))\b", _t):
            _p = m.group(1)
            if _p.lower().endswith(("readme.md",)):
                continue
            _c.append(_p)
        return list(dict.fromkeys(_c))[:8]
    except Exception:
        return []

