"""Extracted from gama_harness (_bench_sid_has) into gama_core.runtime.bench_sid_has; live harness context resolved at call time."""


def _bench_sid_has(harness, sid):
    h = harness
    _BENCH_SIDS = h._BENCH_SIDS
    _BENCH_SIDS_LOCK = h._BENCH_SIDS_LOCK
    try:
        _s = str(sid or "")
        # BENCH_SID_PREFIX_V1 (2026-12-08, dokaz bench48 nodec: sid "swe-pytest-dev__pytest-7168-..."
        # X-Bench-Run:1 (server tada doda sid u _BENCH_SIDS).
        with _BENCH_SIDS_LOCK:
            return _s in _BENCH_SIDS
    except Exception:
        return False

