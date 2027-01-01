"""Extracted from gama_harness (gama_plugin_scan); live harness context resolved at call time."""


def plugin_scan(harness, verbose=True):
    """Skeniraj plugins/*/plugin.json. Nevalidno -> preskoci + log (ne rusi start)."""
    h = harness
    PLUGINS = h.PLUGINS
    PLUGIN_DIR = h.PLUGIN_DIR
    PLUGIN_MAX_TIMEOUT = h.PLUGIN_MAX_TIMEOUT
    PLUGIN_SKIPPED = h.PLUGIN_SKIPPED
    PLUGIN_TOOLS = h.PLUGIN_TOOLS
    _PLUGIN_LOCK = h._PLUGIN_LOCK
    _plugin_disabled_set = h._plugin_disabled_set
    _plugin_log = h._plugin_log
    _plugin_refresh_sig = h._plugin_refresh_sig
    _plugin_sync_tools = h._plugin_sync_tools
    _plugin_validate = h._plugin_validate
    _safe_mode_on = h._safe_mode_on
    json = h.json
    os = h.os
    with _PLUGIN_LOCK:
        PLUGINS.clear()
        PLUGIN_TOOLS.clear()
        PLUGIN_SKIPPED.clear()
        if _safe_mode_on():
            _plugin_refresh_sig()
            return
        disabled = _plugin_disabled_set()
        PLUGINS = h.PLUGINS
        PLUGIN_DIR = h.PLUGIN_DIR
        PLUGIN_MAX_TIMEOUT = h.PLUGIN_MAX_TIMEOUT
        PLUGIN_SKIPPED = h.PLUGIN_SKIPPED
        PLUGIN_TOOLS = h.PLUGIN_TOOLS
        json = h.json
        os = h.os
        if "__corrupt__" in disabled:
            _plugin_log("disabled lista korumpirana — preskacem sve pluginove (fail-closed)", "error")
            _plugin_refresh_sig()
            return
        found = 0
        try:
            dirs = sorted(os.listdir(PLUGIN_DIR)) if os.path.isdir(PLUGIN_DIR) else []
        except Exception as e:
            dirs = []
            _plugin_log("ne mogu citati %s: %s" % (PLUGIN_DIR, str(e)[:120]), "error")
        for d in dirs:
            pdir = os.path.join(PLUGIN_DIR, d)
            mf_path = os.path.join(pdir, "plugin.json")
            if not os.path.isdir(pdir) or not os.path.isfile(mf_path):
                continue
            found += 1
            try:
                with open(mf_path, "r", encoding="utf-8") as f:
                    mf = json.load(f)
            except Exception as e:
                PLUGIN_SKIPPED[d] = "JSON greska: %s" % str(e)[:140]
                _plugin_log("preskocen '%s': %s" % (d, PLUGIN_SKIPPED[d]), "warning")
                continue
            errs = _plugin_validate(mf, d)
            PLUGIN_SKIPPED = h.PLUGIN_SKIPPED
            PLUGIN_TOOLS = h.PLUGIN_TOOLS
            PLUGIN_MAX_TIMEOUT = h.PLUGIN_MAX_TIMEOUT
            if errs:
                PLUGIN_SKIPPED[d] = "; ".join(errs)[:300]
                _plugin_log("preskocen '%s': %s" % (d, PLUGIN_SKIPPED[d]), "warning")
                continue
            PLUGINS[d] = mf
            if d in disabled:
                _plugin_log("'%s' je disabled (_plugins_disabled.json) - alati se ne registruju" % d)
                continue
            for t in (mf.get("tools") or []):
                full = "plugin__%s__%s" % (d, t.get("name"))
                if full in PLUGIN_TOOLS:
                    continue
                PLUGIN_TOOLS[full] = {
                    "plugin": d,
                    "tool": str(t.get("name")),
                    "description": str(t.get("description") or "")[:1200],
                    "schema": t.get("parameters", t.get("schema")),
                    "command": [str(x) for x in (t.get("command") or [])],
                    "timeout_s": min(PLUGIN_MAX_TIMEOUT, float(t.get("timeout_s") or 20)),
                    "side_effect": str(t.get("side_effect") or "none").strip().lower(),
                    "permissions": mf.get("permissions") or {},
                }
        _plugin_sync_tools()
        PLUGIN_TOOLS = h.PLUGIN_TOOLS
        _plugin_refresh_sig()
        PLUGINS = h.PLUGINS
        PLUGIN_TOOLS = h.PLUGIN_TOOLS
        PLUGIN_SKIPPED = h.PLUGIN_SKIPPED
        if verbose:
            _plugin_log("scan gotov: %d manifesta, %d aktivnih plugina, %d alata, %d preskoceno"
                        % (found, len([p for p in PLUGINS if p not in disabled]),
                           len(PLUGIN_TOOLS), len(PLUGIN_SKIPPED)))
        return {"ok": True, "found": found, "plugins": len(PLUGINS),
                "enabled": len([p for p in PLUGINS if p not in disabled]),
                "tools": len(PLUGIN_TOOLS), "skipped": len(PLUGIN_SKIPPED)}


