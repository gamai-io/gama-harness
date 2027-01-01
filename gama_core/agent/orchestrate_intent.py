"""Extracted from gama_harness (_orchestrate_intent) into gama_core.agent.orchestrate_intent; live harness context resolved at call time."""


def _orchestrate_intent(harness, text):
    h = harness
    _ORCH_RE = h._ORCH_RE
    try:
        t = str(text or "")
        if len(t) < 8:
            return False
        return bool(_ORCH_RE.search(t))
    except Exception:
        return False

