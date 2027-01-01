"""Extracted from gama_harness (_sse_ring_add) into gama_core.runtime.sse_ring_add; live harness context resolved at call time."""


def _sse_ring_add(harness, sid, ev):
    h = harness
    _STREAM_RING = h._STREAM_RING
    _STREAM_RING_LOCK = h._STREAM_RING_LOCK
    _STREAM_RING_MAX = h._STREAM_RING_MAX
    json = h.json
    try:
        _s = str(sid or "")
        if not _s or not isinstance(ev, dict):
            return
        _q = ev.get("_sse_seq")
        if _q is None:
            return
        _q = int(_q)
        with _STREAM_RING_LOCK:
            _dq = _STREAM_RING.get(_s)
            if _dq is None:
                from collections import deque as _dqcls
                _dq = _dqcls(maxlen=_STREAM_RING_MAX)
                _STREAM_RING[_s] = _dq
                if len(_STREAM_RING) > 2000:
                    _STREAM_RING.pop(next(iter(_STREAM_RING)), None)
            if (not _dq) or int(_dq[-1][0]) < _q:
                _dq.append((_q, json.loads(json.dumps(ev, ensure_ascii=False, default=str))))
    except Exception:
        pass

