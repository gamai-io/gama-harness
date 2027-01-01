"""Extracted from gama_harness (_bench_net_block) into gama_core.security.bench_net_block; live harness context resolved at call time."""


def _bench_net_block(harness, cmd, sid=None):
    """Return dict (blocked) if it's a bench session and the command goes to the network; otherwise None."""
    h = harness
    _BENCH_NET_RE = h._BENCH_NET_RE
    _CUR_SID_V = h._CUR_SID_V
    _re = h._re
    log = h.log
    os = h.os
    try:
        _s = str(sid if sid is not None else (_CUR_SID_V.get() or ""))
        if not _s.startswith(("swe-", "swebench-")):
            return None
        if str(os.environ.get("GAMA_BENCH_NET", "1")).strip().lower() in ("0", "false", "off", "no"):
            return None
        _c = str(cmd or "")
        if not _c.strip():
            return None
        _m = _BENCH_NET_RE.search(_c)
        if not _m:
            return None
        if _m.group(1).lower().startswith("http") and _re.search(r"https?://(127\.0\.0\.1|localhost)", _c):
            return None
        log("BENCH_NO_NET_V1: blokirano u mjernoj sesiji: %s" % _c[:120], "warn")
        return {"ok": False, "blocked": "bench_no_net", "tool": "run",
                "err": "BENCH_NO_NET_V1: benchmark session must not access the network (e.g. downloading official"
                       "patcha sa GitHuba). Radi iz repoa: fs_read/fs_grep/test_run."}
    except Exception:
        return None

