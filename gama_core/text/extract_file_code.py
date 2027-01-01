"""Extracted from gama_harness (_extract_file_code) into gama_core.text.extract_file_code; live harness context resolved at call time."""


def _extract_file_code(harness, txt):
    """Extract the complete file content from the LLM response (fence or from the first code token)."""
    h = harness
    _re = h._re
    t = str(txt or "").replace("\r\n", "\n")
    m = _re.search(r"```(?:python|py)?\s*\n(.*?)```", t, _re.S | _re.I)
    if m:
        return m.group(1).strip("\n") + "\n"
    m = _re.search(r"```(?:python|py)?\s*\n(.*)$", t, _re.S | _re.I)
    if m:
        return m.group(1).strip("\n") + "\n"
    lines = t.split("\n")
    for i, ln in enumerate(lines):
        if _re.match(r"^\s*(#!|import |from |def |class |\"\"\"|\x27\x27\x27|# )", ln):
            return "\n".join(lines[i:]).strip("\n") + "\n"
    return t.strip("\n") + "\n" if t.strip() else ""

