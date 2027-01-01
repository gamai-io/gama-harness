"""Extracted from gama_harness (_review_count_pytest) into gama_core.validation.review_count_pytest; live harness context resolved at call time."""


def _review_count_pytest(harness, out):
    h = harness
    _re = h._re
    c = {"passed": 0, "failed": 0, "error": 0, "skipped": 0, "collected": 0}
    for m in _re.finditer(r"(\d+)\s+(passed|failed|error|errors|skipped)", out or "", _re.I):
        k = m.group(2).lower()
        if k in ("error", "errors"):
            k = "error"
        if k in ("passed", "failed", "error", "skipped"):
            c[k] += int(m.group(1))
    m = _re.search(r"collected\s+(\d+)\s+items?", out or "", _re.I)
    if m:
        c["collected"] = int(m.group(1))
    return c

