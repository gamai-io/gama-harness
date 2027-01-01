"""Extracted from gama_harness (_bench_sid_note) into gama_core.runtime.bench_sid_note; live harness context resolved at call time."""


def _bench_sid_note(harness, sid):
    """Remember that the sid is a measurement one (so the UI can hide test sessions from the list)."""
    h = harness
    _BENCH_SIDS = h._BENCH_SIDS
    _BENCH_SIDS_FILE = h._BENCH_SIDS_FILE
    _BENCH_SIDS_LOCK = h._BENCH_SIDS_LOCK
    _bench_sid_add = h._bench_sid_add
    json = h.json
    os = h.os
    try:
        _s = str(sid or "")
        if not _s:
            return
        _bench_sid_add(_s)
        _cur = set()
        with _BENCH_SIDS_LOCK:
            _cur = set(_BENCH_SIDS)
        _tmp = _BENCH_SIDS_FILE + ".tmp"
        json.dump(sorted(_cur)[-3000:], open(_tmp, "w", encoding="utf-8"))
        os.replace(_tmp, _BENCH_SIDS_FILE)
    except Exception:
        pass

