"""Extracted from gama_harness (_decode_llm_text) into gama_core.text.decode_llm_text; live harness context resolved at call time."""


def _decode_llm_text(harness, v):
    """bytes -> utf-8/errors=replace; str -> fix mojibake if present."""
    h = harness
    _fix_mojibake = h._fix_mojibake
    if isinstance(v, (bytes, bytearray)):
        try:
            return _fix_mojibake(bytes(v).decode("utf-8", "replace"))
        except Exception:
            return str(v)
    return _fix_mojibake(v)

