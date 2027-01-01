"""Extracted from gama_harness (_perf_begin) into gama_core.runtime.perf_begin; live harness context resolved at call time."""


def _perf_begin(harness, sid=""):
    h = harness
    _PERF_TLS = h._PERF_TLS
    time = h.time
    try:
        _PERF_TLS.t0 = time.time()
        _PERF_TLS.sid = str(sid or "")
    except Exception:
        pass

