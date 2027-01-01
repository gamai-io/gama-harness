"""Extracted from gama_harness (_plugin_disabled_write) into gama_core.plugins.plugin_disabled_write; live harness context resolved at call time."""


def _plugin_disabled_write(harness, names):
    h = harness
    _PLUGINS_DISABLED_PATH = h._PLUGINS_DISABLED_PATH
    _plugin_log = h._plugin_log
    json = h.json
    os = h.os
    try:
        tmp = _PLUGINS_DISABLED_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(sorted(set(str(x) for x in names)), f, ensure_ascii=False, indent=1)
        os.replace(tmp, _PLUGINS_DISABLED_PATH)
        return True
    except Exception as e:
        _plugin_log("ne mogu upisati %s: %s" % (_PLUGINS_DISABLED_PATH, str(e)[:120]), "error")
        return False

