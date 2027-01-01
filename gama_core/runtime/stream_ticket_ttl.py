"""Extracted from gama_harness (_stream_ticket_ttl) into gama_core.runtime.stream_ticket_ttl; live harness context resolved at call time."""


def _stream_ticket_ttl(harness):
    h = harness
    os = h.os
    try:
        _t = int(os.environ.get("GAMA_STREAM_TICKET_TTL", "60"))
    except Exception:
        _t = 60
    return max(10, min(300, _t))

