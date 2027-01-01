"""Extracted from gama_harness (_line_scope) into gama_core.validation.line_scope; live harness context resolved at call time."""


def _line_scope(harness, line):
    h = harness
    _SCOPE_TAG_RE = h._SCOPE_TAG_RE
    _re = h._re
    m = _SCOPE_TAG_RE.search(str(line))
    if m:
        return m.group(1)
    if _re.search(r"\[harness\]:\s*Q:", str(line)) or _re.search(r"\]:\s*GAMA zapis:", str(line)):
        return "sid:legacy"
    return "global"   # no tag = global (backward compat)

