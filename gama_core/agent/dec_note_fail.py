"""Extracted from gama_harness (_dec_note_fail) into gama_core.agent.dec_note_fail; live harness context resolved at call time."""


def _dec_note_fail(harness, reason=""):
    h = harness
    _DEC_BREAK = h._DEC_BREAK
    log = h.log
    os = h.os
    time = h.time
    try:
        _DEC_BREAK["fails"] = int(_DEC_BREAK.get("fails") or 0) + 1
        if _DEC_BREAK["fails"] >= 2:
            _DEC_BREAK["until"] = time.time() + float(os.environ.get("GAMA_DECIDE_COOLDOWN", "600") or 600)
            log("DECIDE_BREAKER_V1: ruter nedostupan (%s) -> iskljucen %ss (heuristika)" % (
                str(reason)[:60], os.environ.get("GAMA_DECIDE_COOLDOWN", "600")), "warn")
    except Exception:
        pass

