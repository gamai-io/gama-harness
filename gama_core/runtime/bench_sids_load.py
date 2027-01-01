"""Extracted from gama_harness (_bench_sids_load) into gama_core.runtime.bench_sids_load; live harness context resolved at call time."""


def _bench_sids_load(harness):
    h = harness
    _BENCH_SIDS = h._BENCH_SIDS
    _BENCH_SIDS_FILE = h._BENCH_SIDS_FILE
    _BENCH_SIDS_LOCK = h._BENCH_SIDS_LOCK
    json = h.json
    os = h.os
    try:
        if os.path.isfile(_BENCH_SIDS_FILE):
            _d = json.load(open(_BENCH_SIDS_FILE, encoding="utf-8")) or []
            if isinstance(_d, list):
                with _BENCH_SIDS_LOCK:
                    _BENCH_SIDS.update(str(x) for x in _d[:5000])
    except Exception:
        pass

