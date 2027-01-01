"""Extracted from gama_harness (_strip_tool_markup) into gama_core.text.strip_tool_markup; live harness context resolved at call time."""


def _strip_tool_markup(harness, s):
    """STRIP_TOOL_MARKUP_V1 (2026-10-31): ukloni sav tool-call markup iz odgovora (DSML, <tool_call>, <function=>, <|...|>)."""
    h = harness
    _SPECIAL_TOK_RE = h._SPECIAL_TOK_RE
    _TOOL_MARKUP_RE = h._TOOL_MARKUP_RE
    _re = h._re
    _strip_dsml = h._strip_dsml
    try:
        t = str(s or "")
    except Exception:
        return s
    t = _strip_dsml(t)
    t = _TOOL_MARKUP_RE.sub("", t)
    t = _SPECIAL_TOK_RE.sub("", t)
    t = _re.sub(r"(?is)<\s*\|?\s*DSML\s*\|?.*$", "", t)
    return t.strip()

