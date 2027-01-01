"""Extracted from gama_harness (_dec_available) into gama_core.agent.dec_available; live harness context resolved at call time."""


def _dec_available(harness):
    h = harness
    _DEC_BREAK = h._DEC_BREAK
    time = h.time
    try:
        if time.time() < float(_DEC_BREAK.get("until") or 0):
            return False
    except Exception:
        pass
    return True

