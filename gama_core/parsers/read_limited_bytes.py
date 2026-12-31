"""Extracted from gama_harness (gama_read_limited_bytes); live harness context resolved at call time."""


def read_limited_bytes(harness, r, max_bytes=600 * 1024):
    """FETCH_SIZE_CAP_V1: read at most max_bytes from a response; return (raw_bytes, truncated)."""
    h = harness
    truncated = False
    try:
        if hasattr(r, "iter_content"):
            _chunks, _total = [], 0
            for _ch in r.iter_content(65536):
                if not _ch:
                    continue
                _chunks.append(_ch)
                _total += len(_ch)
                if _total >= max_bytes:
                    truncated = True
                    break
            _raw = b"".join(_chunks)
            if len(_raw) > max_bytes:
                _raw = _raw[:max_bytes]
                truncated = True
            return _raw, truncated
    except Exception:
        pass
    try:  # bounded raw fallback before touching r.content (which may load an unbounded body)
        _raw_stream = getattr(r, "raw", None)
        if _raw_stream is not None and hasattr(_raw_stream, "read"):
            _raw_r = _raw_stream.read(int(max_bytes) + 1)
            if isinstance(_raw_r, (bytes, bytearray)):
                _raw_r = bytes(_raw_r)
                truncated = len(_raw_r) > int(max_bytes)
                return _raw_r[:int(max_bytes)], truncated
    except Exception:
        pass
    try:
        _raw = bytes(getattr(r, "content", b"") or b"")
        if len(_raw) > max_bytes:
            _raw = _raw[:max_bytes]
            truncated = True
        return _raw, truncated
    except Exception:
        return b"", truncated


