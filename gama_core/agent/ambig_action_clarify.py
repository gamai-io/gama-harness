"""Extracted from gama_harness (_ambig_action_clarify) into gama_core.agent.ambig_action_clarify; live harness context resolved at call time."""


def _ambig_action_clarify(harness, text):
    h = harness
    _AMBIG_ACTION_RE = h._AMBIG_ACTION_RE
    _re = h._re
    _t = str(text or "")
    if not _AMBIG_ACTION_RE.match(_t):
        return False
    if _re.search(r"(?:^|\s)(?:/[\w.\-/]+|~/[\w.\-/]+|[A-Za-z]:\\|https?://)", _t):
        return False
    return True

