"""Extracted from gama_harness (_conv_mem_skip_sid) into gama_core.memory.conv_mem_skip_sid; live harness context resolved at call time."""


def _conv_mem_skip_sid(harness, sid):
    h = harness
    _bench_sid_is = h._bench_sid_is
    _looks_bench_sid = h._looks_bench_sid
    s = str(sid or "")
    if not s or s.startswith("sub-"):
        return True
    try:
        if _bench_sid_is(s):
            return True
    except Exception:
        pass
    try:
        if _looks_bench_sid(s, ""):
            return True
    except Exception:
        pass
    return False

