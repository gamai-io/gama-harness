"""Extracted from gama_harness (_sse_ring_since) into gama_core.runtime.sse_ring_since; live harness context resolved at call time."""


def _sse_ring_since(harness, sid, last_id):
    h = harness
    _STREAM_RING = h._STREAM_RING
    _STREAM_RING_LOCK = h._STREAM_RING_LOCK
    try:
        _s = str(sid or "")
        _lid = int(last_id or 0)
        with _STREAM_RING_LOCK:
            _dq = _STREAM_RING.get(_s)
            if not _dq:
                return []
            return [(int(q), dict(ev)) for q, ev in _dq if int(q) > _lid]
    except Exception:
        return []

