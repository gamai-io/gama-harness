"""Extracted from gama_harness (_plugin_hot_reload_interval) into gama_core.plugins.plugin_hot_reload_interval; live harness context resolved at call time."""


def _plugin_hot_reload_interval(harness):
    h = harness
    os = h.os
    try:
        _v = float(os.environ.get("GAMA_PLUGIN_HOT_RELOAD_INTERVAL", "2.0"))
        if _v != _v or _v <= 0:
            return 2.0
        return _v
    except Exception:
        return 2.0

