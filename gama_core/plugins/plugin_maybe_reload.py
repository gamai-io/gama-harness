"""Extracted from gama_harness (_plugin_maybe_reload) into gama_core.plugins.plugin_maybe_reload; live harness context resolved at call time."""


def _plugin_maybe_reload(harness):
    """If hot reload enabled and signature changed (with throttle) -> _plugin_scan.

    Fail-open: never throws exception; returns True only if scan was started.
    """
    h = harness
    _PLUGIN_HOT_RELOAD_STATE = h._PLUGIN_HOT_RELOAD_STATE
    _PLUGIN_LOCK = h._PLUGIN_LOCK
    _plugin_hot_reload_interval = h._plugin_hot_reload_interval
    _plugin_hot_reload_on = h._plugin_hot_reload_on
    _plugin_log = h._plugin_log
    _plugin_refresh_sig = h._plugin_refresh_sig
    _plugin_scan = h._plugin_scan
    _plugin_signature = h._plugin_signature
    time = h.time
    try:
        if not _plugin_hot_reload_on():
            return False
        _interval = _plugin_hot_reload_interval()
        with _PLUGIN_LOCK:
            _now = time.monotonic()
            _last = _PLUGIN_HOT_RELOAD_STATE.get("last_check") or 0.0
            if _last and (_now - _last) < _interval:
                return False
            _PLUGIN_HOT_RELOAD_STATE["last_check"] = _now
            _sig = _plugin_signature()
            _prev = _PLUGIN_HOT_RELOAD_STATE.get("sig")
            if _prev is not None and _sig == _prev:
                return False
            _plugin_scan(verbose=True)
            _plugin_refresh_sig()
            return True
    except Exception as _e:
        try:
            _plugin_log("hot reload greska (ignorirano): %s" % str(_e)[:160], "warning")
        except Exception:
            pass
        return False

