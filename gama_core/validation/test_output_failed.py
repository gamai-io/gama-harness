"""Extracted from gama_harness (_test_output_failed) into gama_core.validation.test_output_failed; live harness context resolved at call time."""


def _test_output_failed(harness, out_text):
    """TEST_OUTPUT_FAILED_V1 (CMP4 T05): rc=0 nije dovoljan — skripta moze ispisati FAIL bez exit koda."""
    h = harness
    _re = h._re
    try:
        _o = str(out_text or "")
        return bool(_re.search(r"(?i)(traceback|assertionerror|\bima\s+gre[sš][a-zA-Z]*\b|\bnije\s+pro[sš]lo\b|"
                               r"\bne\s+prolazi\b|(?<![0-9] )(?<!no )\bfail(?:ed|ure)?\b(?!\s*[:=]?\s*0\b)|\bgre[sš]k[aie]\b|"
                               r"[1-9]\d*\s+errors?\b|\berror\s*:|no\s+tests\s+ran|✗|❌)", _o))
    except Exception:
        return False

