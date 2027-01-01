"""Extracted from gama_harness (_perf_mark) into gama_core.runtime.perf_mark; live harness context resolved at call time."""


def _perf_mark(harness, stage, sid="", extra=""):
    """PHASE_TRACE_V1: faze zahtjeva + p50/p95 u _perf.jsonl."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _PERF_TLS = h._PERF_TLS
    json = h.json
    log = h.log
    time = h.time
    try:
        _now = time.time()
        _t0p = getattr(_PERF_TLS, "t0", None)
        if not _t0p:
            _PERF_TLS.t0 = _now
            _t0p = _now
        _ms = int((_now - _t0p) * 1000)
        _sidp = str(sid or getattr(_PERF_TLS, "sid", "") or _CUR_SID_V.get() or "")[:40]
        log("PHASE_TRACE_V1 stage=%s ms=%d sid=%s %s" % (stage, _ms, _sidp, str(extra or "")[:120]))
        try:
            with open("workspace/_perf.jsonl", "a", encoding="utf-8") as _pf:
                _pf.write(json.dumps({"ts": _now, "stage": stage, "ms": _ms, "sid": _sidp,
                                      "extra": str(extra or "")[:120]}) + "\n")
        except Exception:
            pass
    except Exception:
        pass

