"""Extracted from gama_harness (_read_limited_text) into gama_core.tools.read_limited_text; live harness context resolved at call time."""


def _read_limited_text(harness, r, max_bytes=600 * 1024):
    """FETCH_SIZE_CAP_V1: never download unbounded response bodies (charset-aware)."""
    h = harness
    _decode_body = h._decode_body
    _read_limited_bytes = h._read_limited_bytes
    _raw, _trunc = _read_limited_bytes(r, max_bytes)
    if _raw:
        try:
            _ct = (r.headers.get("content-type") or "") if hasattr(r, "headers") else ""
        except Exception:
            _ct = ""
        return _decode_body(_raw, _ct, truncated=_trunc)
    try:
        return str(r.text or "")[:max_bytes]
    except Exception:
        return ""

