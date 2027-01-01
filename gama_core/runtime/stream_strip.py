"""Extracted from gama_harness (_stream_strip) into gama_core.runtime.stream_strip; live harness context resolved at call time."""


def _stream_strip(harness, o, depth=0):
    h = harness
    _STREAM_STRIP_KEYS = h._STREAM_STRIP_KEYS
    _stream_strip = h._stream_strip
    if depth > 6:
        return None
    if isinstance(o, dict):
        _r = {}
        for k, v in o.items():
            if str(k).lower() in _STREAM_STRIP_KEYS:
                continue
            _r[k] = _stream_strip(v, depth + 1)
        return _r
    if isinstance(o, list):
        return [_stream_strip(x, depth + 1) for x in o[:50]]
    if isinstance(o, str) and len(o) > 4000:
        return o[:4000]
    return o

