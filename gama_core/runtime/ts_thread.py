"""Extracted from gama_harness (gama_ts_thread); live harness context resolved at call time."""


def ts_thread(harness, target, args=(), kwargs=None, daemon=True, name=None):
    """TOOLSET_THREAD_V1 (2026-11-06): ContextVar and threading.local are NOT inherited
    into a new thread, so allowlist (X-Gama-Tools/tools) in worker becomes None => fail-open.
    Snapshot _TOOLSET_V and _TOOLSPEC_TLS.raw at start time and set them inside the thread
    before calling target. Return Thread object."""
    h = harness
    _BUDGET_TLS = h._BUDGET_TLS
    _REQ_FALLBACK_MODEL_V = h._REQ_FALLBACK_MODEL_V
    _TOOLSET_V = h._TOOLSET_V
    _TOOLSPEC_TLS = h._TOOLSPEC_TLS
    _budget_override = h._budget_override
    _cur_sid_any = h._cur_sid_any
    _set_cur_sid = h._set_cur_sid
    threading = h.threading
    try:
        _cur = _TOOLSET_V.get()
        _snap = frozenset(_cur) if _cur is not None else None
    except Exception:
        _snap = None
    try:
        _raw = getattr(_TOOLSPEC_TLS, "raw", None)
    except Exception:
        _raw = None
    try:  # SID_THREAD_PROP_V1: sid must enter the tool thread (CHANGES/rewind/attribution)
        _sid_t = str(_cur_sid_any() or "")
    except Exception:
        _sid_t = ""
    try:
        _fb_t = _REQ_FALLBACK_MODEL_V.get()
    except Exception:
        _fb_t = None
    try:
        _bud_tls = _BUDGET_TLS
        _bud_usd = getattr(_bud_tls, "max_usd", None)
        _bud_tok = getattr(_bud_tls, "max_tokens", None)
    except Exception:
        _bud_usd, _bud_tok = None, None

    def _bootstrap():
        _tok = None
        try:
            if _sid_t:
                _set_cur_sid(_sid_t)
        except Exception:
            pass
        try:
            if _fb_t is not None:
                _REQ_FALLBACK_MODEL_V.set(_fb_t)
            if _bud_usd is not None or _bud_tok is not None:
                _budget_override(_bud_usd, _bud_tok)
        except Exception:
            pass
        try:
            if _snap is not None:
                _tok = _TOOLSET_V.set(set(_snap))
            if _raw is not None:
                try:
                    _TOOLSPEC_TLS.raw = _raw
                except Exception:
                    pass
            target(*(args or ()), **(kwargs or {}))
        finally:
            if _tok is not None:
                try:
                    _TOOLSET_V.reset(_tok)
                except Exception:
                    pass

    _t = threading.Thread(target=_bootstrap, daemon=daemon, name=name)
    _t.start()
    return _t


