"""Extracted from gama_harness (_is_multistep) into gama_core.agent.is_multistep; live harness context resolved at call time."""


def _is_multistep(harness, t):
    h = harness
    _CODE_ACT_RE = h._CODE_ACT_RE
    _CODE_SEQ_RE = h._CODE_SEQ_RE
    try:
        t = str(t or "")
        if _CODE_SEQ_RE.search(t):
            return True
        return len(set(m.group(0).lower() for m in _CODE_ACT_RE.finditer(t))) >= 3
    except Exception:
        return False

