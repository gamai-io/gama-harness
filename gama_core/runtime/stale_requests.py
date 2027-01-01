"""Extracted from gama_harness (_stale_requests) into gama_core.runtime.stale_requests; live harness context resolved at call time."""


def _stale_requests(harness, now=None, limit=300.0):
    h = harness
    _REQ_ACTIVE = h._REQ_ACTIVE
    _REQ_LOCK = h._REQ_LOCK
    time = h.time
    try:
        _now = float(now if now is not None else time.time())
        _lim = float(limit)
        with _REQ_LOCK:
            _items = [(rid, dict(v)) for rid, v in _REQ_ACTIVE.items()]
        _out = []
        for _rid, _v in _items:
            try:
                _pth = str(_v.get("path") or "")
                if _pth.startswith("/stream") or _pth.startswith("/sse") or _pth.startswith("/eyes.jpg"):
                    continue  # STALE_SKIP_STREAM_V1: SSE/stream is long-running by design
                _age = _now - float(_v.get("start_ts") or 0)
            except Exception:
                continue
            if _age >= _lim:
                _v["rid"] = _rid
                _v["age"] = round(_age, 1)
                _out.append(_v)
        _out.sort(key=lambda x: float(x.get("age") or 0), reverse=True)
        return _out
    except Exception:
        return []

