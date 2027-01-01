"""Extracted from gama_harness (_eyes_bytes) into gama_core.media.eyes_bytes; live harness context resolved at call time."""


def _eyes_bytes(harness, node, ttl=None):
    """Return raw JPEG bytes if fresh (latest-wins), otherwise None."""
    h = harness
    EYES_LATEST = h.EYES_LATEST
    EYES_LOCK = h.EYES_LOCK
    EYES_TTL = h.EYES_TTL
    time = h.time
    ttl = EYES_TTL if ttl is None else float(ttl)
    with EYES_LOCK:
        e = EYES_LATEST.get(str(node or "?").strip().lower())
        if not e:
            return None
        if (time.time() - float(e.get("ts") or 0)) > ttl:
            return None
        return e.get("jpg")

