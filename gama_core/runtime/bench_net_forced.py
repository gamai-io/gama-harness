"""Extracted from gama_harness (_bench_net_forced) into gama_core.runtime.bench_net_forced; live harness context resolved at call time."""


def _bench_net_forced(harness, sid=None):
    """BENCH_NO_NET_FORCED_V1: benchmark session (swe-/swebench-) never gets net sandbox."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    os = h.os
    try:
        _s = str(sid if sid is not None else (_CUR_SID_V.get() or ""))
        if not _s.startswith(("swe-", "swebench-")):
            return False
        return str(os.environ.get("GAMA_BENCH_NET", "1")).strip().lower() not in ("0", "false", "off", "no")
    except Exception:
        return False

