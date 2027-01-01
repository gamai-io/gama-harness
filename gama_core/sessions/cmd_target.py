"""Extracted from gama_harness (_cmd_target) into gama_core.sessions.cmd_target; live harness context resolved at call time."""


def _cmd_target(harness, cmd):
    """Extract target file from shell command (>, tee, sed -i, cp/mv) for card dedupe."""
    h = harness
    _re = h._re
    try:
        _c = str(cmd or "")
        for _pat in (r">>?\s*([^\s;&|]+)", r"\btee\s+(?:-a\s+)?([^\s;&|]+)",
                     r"\bsed\s+-i[^ ]*\s+[^ ]+\s+([^\s;&|]+)", r"\bcp\s+[^ ]+\s+([^\s;&|]+)",
                     r"\bmv\s+[^ ]+\s+([^\s;&|]+)"):
            _m = _re.search(_pat, _c)
            if _m:
                return _m.group(1).strip("'\"")
    except Exception:
        pass
    return ""

