"""Extracted from gama_harness (_no_progress_jaccard) into gama_core.validation.no_progress_jaccard; live harness context resolved at call time."""


def _no_progress_jaccard(harness, a, b):
    """Jaccard slicnost dva skupa rijeci: |A^B| / |A|B|."""
    h = harness
    try:
        if not a and not b:
            return 1.0
        union = len(a | b)
        if not union:
            return 1.0
        return float(len(a & b)) / float(union)
    except Exception:
        return 0.0

