"""Extracted from gama_harness (_stream_oc_sid) into gama_core.runtime.stream_oc_sid; live harness context resolved at call time."""


def _stream_oc_sid(harness, oc):
    h = harness
    try:
        pr = oc.get("properties") if isinstance(oc, dict) else None
        if not isinstance(pr, dict):
            return ""
        for _k in ("sessionID", "sessionId"):
            if pr.get(_k):
                return str(pr.get(_k))
        for _sub in ("part", "info", "message"):
            _v = pr.get(_sub)
            if isinstance(_v, dict) and (_v.get("sessionID") or _v.get("sessionId")):
                return str(_v.get("sessionID") or _v.get("sessionId"))
    except Exception:
        pass
    return ""

