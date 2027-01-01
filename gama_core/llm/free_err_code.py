"""Extracted from gama_harness (_free_err_code) into gama_core.llm.free_err_code; live harness context resolved at call time."""


def _free_err_code(harness, jj):
    """Return the message if the JSON body carries a 429/503/engine error, otherwise None."""
    h = harness
    try:
        if not isinstance(jj, dict):
            return None
        err = jj.get("error")
        if not err:
            return None
        if isinstance(err, dict):
            code = err.get("code") or err.get("status")
            msg = str(err.get("message") or "")
        else:
            code, msg = None, str(err)
        try:
            code = int(code)
        except Exception:
            code = 0
        ml = msg.lower()
        if code in (429, 503) or "rate limit" in ml or "rate-limit" in ml or "engine" in ml:
            return msg or "engine_error"
    except Exception:
        return None
    return None

