"""Extracted from gama_harness (_todo_sid_safe) into gama_core.sessions.todo_sid_safe; live harness context resolved at call time."""


def _todo_sid_safe(harness, sid):
    h = harness
    _re = h._re
    _s = str(sid or "").strip()
    if not _s:
        return ""
    _s = _re.sub(r"[^A-Za-z0-9_.:@|-]", "_", _s)[:120]
    _s = _s.replace("..", "_").lstrip(".")
    if _s in (".", "..", ""):
        return ""
    return _s

