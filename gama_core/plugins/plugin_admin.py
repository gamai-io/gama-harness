"""Extracted from gama_harness (gama_plugin_admin); live harness context resolved at call time."""


def plugin_admin(harness, action="list", name=""):
    """plugin_admin: list|reload|enable|disable|info (trajni disable u _plugins_disabled.json)."""
    h = harness
    PLUGINS = h.PLUGINS
    PLUGIN_DIR = h.PLUGIN_DIR
    PLUGIN_SKIPPED = h.PLUGIN_SKIPPED
    PLUGIN_TOOLS = h.PLUGIN_TOOLS
    _PLUGIN_LOCK = h._PLUGIN_LOCK
    _plugin_disabled_set = h._plugin_disabled_set
    _plugin_disabled_write = h._plugin_disabled_write
    _plugin_log = h._plugin_log
    _plugin_maybe_reload = h._plugin_maybe_reload
    _plugin_scan = h._plugin_scan
    _re = h._re
    os = h.os
    a = str(action or "list").strip().lower()
    n = str(name or "").strip()
    if n and (len(n) > 80 or ".." in n or not _re.match(r"^[A-Za-z0-9_.-]+$", n)):
        return {"ok": False, "err": "invalid plugin name"}
    try:
        _plugin_maybe_reload()
        PLUGINS = h.PLUGINS
        PLUGIN_SKIPPED = h.PLUGIN_SKIPPED
        PLUGIN_TOOLS = h.PLUGIN_TOOLS
        if a == "list":
            disabled = _plugin_disabled_set()
            items = []
            with _PLUGIN_LOCK:  # PLUGIN_HOT_RELOAD_RACE_V1
                _pl = {k: dict(v) for k, v in PLUGINS.items() if isinstance(v, dict)}
                _pt = dict(PLUGIN_TOOLS)
                _sk = dict(PLUGIN_SKIPPED)
            for p in sorted(_pl):
                mf = _pl[p]
                items.append({"name": p,
                              "version": str(mf.get("version") or ""),
                              "description": str(mf.get("description") or "")[:200],
                              "enabled": p not in disabled,
                              "tools": sorted([f for f, s in _pt.items() if s.get("plugin") == p]),
                              "side_effects": sorted(set(str(t.get("side_effect") or "none")
                                                         for t in (mf.get("tools") or []))),
                              "dir": os.path.join(PLUGIN_DIR, p)})
            return {"ok": True, "action": "list", "count": len(items), "plugins": items,
                    "skipped": [{"name": k, "reason": v} for k, v in sorted(_sk.items())],
                    "tools": sorted(_pt), "dir": PLUGIN_DIR}
        if a == "reload":
            r = _plugin_scan(verbose=True)
            PLUGINS = h.PLUGINS
            PLUGIN_SKIPPED = h.PLUGIN_SKIPPED
            PLUGIN_TOOLS = h.PLUGIN_TOOLS
            r["action"] = "reload"
            r["tool_names"] = sorted(PLUGIN_TOOLS)
            return r
        if a in ("enable", "disable"):
            if not n:
                return {"ok": False, "err": "missing name"}
            pdir = os.path.join(PLUGIN_DIR, n)
            if n not in PLUGINS and n not in PLUGIN_SKIPPED and not os.path.isdir(pdir):
                return {"ok": False, "err": "no plugin '%s'" % n}
            dis = _plugin_disabled_set()
            if a == "disable":
                dis.add(n)
            else:
                dis.discard(n)
            if not _plugin_disabled_write(dis):
                return {"ok": False, "err": "Cannot write _plugins_disabled.json"}
            r = _plugin_scan(verbose=True)
            PLUGINS = h.PLUGINS
            PLUGIN_SKIPPED = h.PLUGIN_SKIPPED
            PLUGIN_TOOLS = h.PLUGIN_TOOLS
            return {"ok": True, "action": a, "name": n, "enabled": a == "enable",
                    "tools": sorted([f for f, s in PLUGIN_TOOLS.items() if s.get("plugin") == n]),
                    "skipped": int(r.get("skipped") or 0)}
        if a == "info":
            if not n:
                return {"ok": False, "err": "missing name"}
            with _PLUGIN_LOCK:  # PLUGIN_HOT_RELOAD_RACE_V1
                _ski = PLUGIN_SKIPPED.get(n)
                _mfi = dict(PLUGINS.get(n) or {}) if isinstance(PLUGINS.get(n), dict) else None
                _pti = {f: dict(s) for f, s in PLUGIN_TOOLS.items() if s.get("plugin") == n}
            if _ski is not None and _mfi is None:
                return {"ok": False, "name": n, "skipped": True, "reason": _ski}
            if not _mfi:
                return {"ok": False, "err": "no plugin '%s'" % n}
            return {"ok": True, "action": "info", "name": n,
                    "enabled": n not in _plugin_disabled_set(),
                    "manifest": _mfi,
                    "tools": {f: {"side_effect": s.get("side_effect"), "timeout_s": s.get("timeout_s"),
                                  "command": s.get("command"), "schema": s.get("schema")}
                              for f, s in _pti.items()},
                    "dir": os.path.join(PLUGIN_DIR, n)}
        return {"ok": False, "err": "Unknown action '%s' (list|reload|enable|disable|info)" % a}
    except Exception as e:
        _plugin_log("plugin_admin greska: %s" % str(e)[:160], "error")
        return {"ok": False, "err": "plugin_admin: %s" % str(e)[:200]}


