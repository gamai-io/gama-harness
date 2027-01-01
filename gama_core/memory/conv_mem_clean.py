"""Extracted from gama_harness (_conv_mem_clean) into gama_core.memory.conv_mem_clean; live harness context resolved at call time."""


def _conv_mem_clean(harness, t, n=2000):
    h = harness
    _re = h._re
    _secret_scrub = h._secret_scrub
    try:
        t = _secret_scrub(str(t or ""))
    except Exception:
        t = str(t or "")
    try:
        t = _re.sub(r"\s+", " ", t).strip()
    except Exception:
        pass
    return t[:n]

