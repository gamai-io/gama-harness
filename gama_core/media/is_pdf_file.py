"""Extracted from gama_harness (_is_pdf_file) into gama_core.media.is_pdf_file; live harness context resolved at call time."""


def _is_pdf_file(harness, path):
    h = harness
    try:
        with open(str(path), "rb") as _f:
            return _f.read(4) == b"%PDF"
    except Exception:
        return False

