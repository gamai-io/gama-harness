"""Extracted from gama_harness (_nt_proc_state) into gama_core.runtime.nt_proc_state; live harness context resolved at call time."""


def _nt_proc_state(harness, rec):
    h = harness
    _st = str(rec.get("status") or "running")
    try:
        p = rec.get("proc")
        if p is not None:
            _rc = p.poll()
            if _rc is not None and _st == "running":
                _st = "exited" if _rc == 0 else "failed"
    except Exception:
        pass
    return _st

