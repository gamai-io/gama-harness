"""Extracted from gama_harness (_calc_tool) into gama_core.tools.calc_tool; live harness context resolved at call time."""


def _calc_tool(harness, args):
    """CALC_TOOL_V1: tool 'calc' {expr} -> number (Decimal-like display, no suffix)."""
    h = harness
    _calc_safe = h._calc_safe
    try:
        a = args if isinstance(args, dict) else {}
        _e = str(a.get("expr") or a.get("expression") or a.get("text") or "").strip()
        if not _e:
            return {"ok": False, "err": "calc: provide expr (e.g. '17% of 250' or '2+2')", "tool": "calc"}
        _v = _calc_safe(_e)
        if isinstance(_v, float) and _v == int(_v) and abs(_v) < 1e15:
            _s = str(int(_v))
        else:
            _s = ("%.10f" % float(_v)).rstrip("0").rstrip(".")
        return {"ok": True, "say": _s, "value": _v, "expr": _e, "tool": "calc"}
    except Exception as e:
        return {"ok": False, "err": "calc: %s" % str(e)[:120], "tool": "calc"}

