"""Extracted from gama_harness (_review_is_code_path) into gama_core.validation.review_is_code_path; live harness context resolved at call time."""


def _review_is_code_path(harness, p):
    h = harness
    _REVIEW_CODE_EXT = h._REVIEW_CODE_EXT
    os = h.os
    try:
        if os.path.isdir(p):
            return True
        return str(p).lower().endswith(_REVIEW_CODE_EXT)
    except Exception:
        return False

