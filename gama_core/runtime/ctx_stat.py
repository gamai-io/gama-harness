"""Extracted from gama_harness (_ctx_stat) into gama_core.runtime.ctx_stat; live harness context resolved at call time."""


def _ctx_stat(harness, sid, full, sent, kind):
    """CTX_METRICS_V1: koliko se konteksta stvarno salje (za mjerenje i /metrics/context)."""
    h = harness
    _CTX_STATS = h._CTX_STATS
    _CTX_STATS_LOCK = h._CTX_STATS_LOCK
    _hist_tokens = h._hist_tokens
    time = h.time
    try:
        _tf = _hist_tokens(full) if full else 0
        _ts = _hist_tokens(sent) if sent else 0
        with _CTX_STATS_LOCK:
            if len(_CTX_STATS) > 1050:
                _oldest = sorted(_CTX_STATS.items(), key=lambda kv: kv[1].get("ts", 0))[:len(_CTX_STATS) - 1000]
                for _k, _ in _oldest:
                    _CTX_STATS.pop(_k, None)
            _CTX_STATS[str(sid or "")] = {"ts": int(time.time()), "kind": kind,
                                          "msgs_full": len(full or []), "msgs_sent": len(sent or []),
                                          "tokens_full": _tf, "tokens_sent": _ts,
                                          "saved_pct": (round(100.0 * (1 - _ts / _tf), 1) if _tf else 0.0)}
    except Exception:
        return

