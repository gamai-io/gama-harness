"""Extracted from gama_harness (_prometheus_text) into gama_core.runtime.prometheus_text; live harness context resolved at call time."""


def _prometheus_text(harness):
    h = harness
    SESSIONS = h.SESSIONS
    _EC_STATS = h._EC_STATS
    _REQ_ACTIVE = h._REQ_ACTIVE
    _REQ_LOCK = h._REQ_LOCK
    _STREAM_LOCK = h._STREAM_LOCK
    _STREAM_SUBS = h._STREAM_SUBS
    _TRUNC_STATS = h._TRUNC_STATS
    _prometheus_text_core = h._prometheus_text_core
    _sc_counter_snapshot = h._sc_counter_snapshot
    _token_metrics_values = h._token_metrics_values
    try:
        _sess = len(SESSIONS)
    except Exception:
        _sess = 0
    try:
        with _REQ_LOCK:
            _active = len(_REQ_ACTIVE)
    except Exception:
        _active = 0
    try:
        with _STREAM_LOCK:
            _subs = len(_STREAM_SUBS)
    except Exception:
        _subs = 0
    return _prometheus_text_core(boot_ts=vars(harness).get("_BOOT_TS"), sessions_len=_sess,
                                 active_requests=_active, stream_subs=_subs,
                                 sc_snapshot=_sc_counter_snapshot, token_values=_token_metrics_values,
                                 trunc_stats=_TRUNC_STATS, ec_stats=_EC_STATS)

