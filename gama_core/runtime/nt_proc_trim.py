"""Extracted from gama_harness (_nt_proc_trim) into gama_core.runtime.nt_proc_trim; live harness context resolved at call time."""


def _nt_proc_trim(harness):
    """Drzi registar malim: max 200 (skini najstarije zavrsene)."""
    h = harness
    _PROCS = h._PROCS
    _PROCS_LOCK = h._PROCS_LOCK
    try:
        with _PROCS_LOCK:
            if len(_PROCS) <= 200:
                return
            _fin = [(r.get("t0") or 0, k) for k, r in _PROCS.items()
                    if str(r.get("status") or "") != "running"]
            _fin.sort()
            for _t, _k in _fin[:(len(_PROCS) - 200)]:
                _PROCS.pop(_k, None)
    except Exception:
        pass

