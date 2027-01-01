"""Extracted from gama_harness (_plugin_disabled_set) into gama_core.plugins.plugin_disabled_set; live harness context resolved at call time."""


def _plugin_disabled_set(harness):
    h = harness
    _PLUGINS_DISABLED_PATH = h._PLUGINS_DISABLED_PATH
    _plugin_log = h._plugin_log
    json = h.json
    try:
        with open(_PLUGINS_DISABLED_PATH, "r", encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            d = d.get("disabled") or []
        return set(str(x) for x in (d or []))
    except FileNotFoundError:
        return set()
    except Exception as _de:
        _plugin_log("disabled lista necitljiva (%s) — fail-closed" % str(_de)[:120], "error")
        return {"__corrupt__"}

