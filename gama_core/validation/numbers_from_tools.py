"""Extracted from gama_harness (_numbers_from_tools) into gama_core.validation.numbers_from_tools; live harness context resolved at call time."""


def _numbers_from_tools(harness, traj):
    """Set of all numbers that ACTUALLY appeared in tool outputs."""
    h = harness
    _re = h._re
    json = h.json
    _nums = set()
    try:
        for t in (traj or []):
            if not isinstance(t, dict):
                continue
            blob = json.dumps(t, ensure_ascii=False)
            for m in _re.finditer(r"\d[\d.,]{2,}", blob):
                _v = m.group(0).replace(".", "").replace(",", "")
                if _v.isdigit():
                    _nums.add(int(_v))
    except Exception:
        pass
    return _nums

