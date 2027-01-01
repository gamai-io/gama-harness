"""Extracted from gama_harness (_strip_code_fence) into gama_core.text.strip_code_fence; live harness context resolved at call time."""


def _strip_code_fence(harness, txt):
    """Skini markdown ograde (trostruki backtick + jezik) da odgovor bude cist kod."""
    h = harness
    s = str(txt or "").strip()
    if s.startswith("```"):
        _i = s.find("\n")
        if _i > 0:
            s = s[_i + 1:]
        _r = s.rstrip()
        if _r.endswith("```"):
            s = _r[:-3]
    return s.strip()

