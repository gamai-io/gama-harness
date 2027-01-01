"""Extracted from gama_harness (_cc_note) into gama_core.validation.cc_note; live harness context resolved at call time."""


def _cc_note(harness, res, timed_out=False):
    h = harness
    _CC_BREAK = h._CC_BREAK
    log = h.log
    os = h.os
    time = h.time
    try:
        if res:
            _CC_BREAK["fails"] = 0
            return
        _CC_BREAK["fails"] = int(_CC_BREAK.get("fails") or 0) + 1
        if _CC_BREAK["fails"] >= 2:
            _CC_BREAK["until"] = time.time() + float(os.environ.get("GAMA_CC_COOLDOWN", "600") or 600)
            log("CC_BREAKER_V1: kompresija konteksta ne uspijeva (%s) -> iskljucena %ss" % (
                "timeout" if timed_out else "prazno", os.environ.get("GAMA_CC_COOLDOWN", "600")), "warn")
    except Exception:
        pass

