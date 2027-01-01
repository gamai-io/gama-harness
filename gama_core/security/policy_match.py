"""Extracted from gama_harness (_policy_match) into gama_core.security.policy_match; live harness context resolved at call time."""


def _policy_match(harness, rule, tool, text):
    """Rule with a space = token sequence (allows whitespace); without a space = tool OR word."""
    h = harness
    _re = h._re
    r = " ".join(str(rule or "").lower().split())
    if not r:
        return False
    if " " not in r:
        if str(tool or "").lower() == r:
            return True
        return bool(_re.search(r"(?<![a-z0-9_])" + _re.escape(r) + r"(?![a-z0-9_])", text))
    toks = r.split(" ")
    pat = r"(?<![a-z0-9_])" + r"[\s\S]{0,80}?".join(_re.escape(t) for t in toks)
    return bool(_re.search(pat, text))

