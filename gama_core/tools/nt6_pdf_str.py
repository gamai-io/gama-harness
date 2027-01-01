"""Extracted from gama_harness (_nt6_pdf_str) into gama_core.tools.nt6_pdf_str; live harness context resolved at call time."""


def _nt6_pdf_str(harness, v):
    """FDF string: ASCII literal or UTF-16BE hex (diacritics)."""
    h = harness
    _s = "" if v is None else str(v)
    try:
        _s.encode("ascii")
        return "(" + _s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"
    except Exception:
        return "<FEFF" + _s.encode("utf-16-be").hex().upper() + ">"

