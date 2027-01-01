"""Extracted from gama_harness (_bench_sid_add) into gama_core.runtime.bench_sid_add; live harness context resolved at call time."""


def _bench_sid_add(harness, sid):
    h = harness
    _BENCH_SIDS = h._BENCH_SIDS
    _BENCH_SIDS_LOCK = h._BENCH_SIDS_LOCK
    try:
        with _BENCH_SIDS_LOCK:
            if len(_BENCH_SIDS) > 500:
                _BENCH_SIDS.clear()
            _BENCH_SIDS.add(str(sid or ""))
    except Exception:
        pass

