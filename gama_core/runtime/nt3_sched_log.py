"""Extracted from gama_harness (_nt3_sched_log) into gama_core.runtime.nt3_sched_log; live harness context resolved at call time."""


def _nt3_sched_log(harness, msg):
    """NATIVE_TOOLS_3_V1: /var/log/gama/schedule.log (fallback WORKDIR/out)."""
    h = harness
    DATA_DIR = h.DATA_DIR
    _nt_iso = h._nt_iso
    os = h.os
    _line = "%s %s\n" % (_nt_iso(), msg)
    for _p in ("/var/log/gama/schedule.log", os.path.join(DATA_DIR, "out", "schedule.log")):
        try:
            os.makedirs(os.path.dirname(_p), exist_ok=True)
            with open(_p, "a", encoding="utf-8") as _f:
                _f.write(_line)
            return _p
        except Exception:
            continue
    return ""

