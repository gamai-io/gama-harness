#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PLUGINS scanner/validator for ~/.gamacode/plugins.

Scans <plugins>/*/plugin.json (at most 50), validates the shape
{name, version, hooks:[{event, cmd}]} where event is from
before_tool|after_tool|on_start, and cmd is a relative and safe path
(no absolute or ".." segments). Missing "hooks" is treated as [].

Stdlib only. Does not touch gama_harness.py and does not restart the service.

Examples:
    python3 gama_plugins.py list --json
    python3 gama_plugins.py validate --json
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys

PLUGINS_DIR = os.path.expanduser(os.path.expanduser(os.environ.get("GAMA_PLUGINS_DIR", "~/.gamacode/plugins")))
MAX_PLUGINS = 50
HOOK_EVENTS = ("before_tool", "after_tool", "on_start")


def _is_safe_rel(cmd):
    """True if cmd is a non-empty relative path without absolute/.. segments."""
    if not isinstance(cmd, str) or not cmd.strip():
        return False
    c = cmd.strip()
    if os.path.isabs(c) or c.startswith("\\\\"):
        return False
    if re.match(r"^[A-Za-z]:[\\/]", c):
        return False
    parts = re.split(r"[\\/]+", c)
    return ".." not in parts


def _validate_one(data):
    """Return (plugin_dict, errors) using canonical SDK validation (accepts legacy hook manifests)."""
    try:
        import gama_plugin_sdk as _sdk
    except Exception as exc:  # pragma: no cover
        return None, ["plugin SDK unavailable: %s" % exc]
    canon, errors, warnings = _sdk.canonical_manifest(data)
    if errors:
        return None, errors
    hooks = []
    for h in canon.get("hooks") or []:
        if isinstance(h, dict):
            hooks.append({"event": h.get("event"), "cmd": h.get("cmd")})
    plugin = {"name": canon.get("name"), "version": canon.get("version"),
              "hooks": hooks, "tool_count": len(canon.get("tools") or []),
              "schema": canon.get("schema"), "legacy": bool(canon.get("legacy")),
              "permissions": canon.get("permissions") or {},
              "hotReload": bool(canon.get("hotReload", False))}
    if warnings:
        plugin["warnings"] = list(warnings)
    return plugin, []


def validate(plugins_dir=None, max_plugins=MAX_PLUGINS):
    """{ok, plugins:[{name,version,hooks,tool_count,schema,legacy,...}], errors:[...]}."""
    root = plugins_dir or PLUGINS_DIR
    plugins = []
    errors = []
    warnings = []
    try:
        paths = sorted(glob.glob(os.path.join(root, "*", "plugin.json")))
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "plugins": [], "errors": ["%s: %s" % (root, e)], "warnings": []}

    root_real = os.path.realpath(root)
    for path in paths[:max_plugins]:
        try:
            rp = os.path.realpath(path)
            if not (rp == root_real or rp.startswith(root_real + os.sep)):
                errors.append("%s: putanja van plugins direktorija" % path)
                continue
            if os.path.getsize(path) > 2 * 1024 * 1024:
                errors.append("%s: plugin.json prevelik (>2MB)" % path)
                continue
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception as e:  # noqa: BLE001
            errors.append("%s: neispravan JSON (%s)" % (path, e.__class__.__name__))
            continue
        plugin, perr = _validate_one(data)
        if perr:
            errors.extend("%s: %s" % (path, msg) for msg in perr)
            continue
        for w in plugin.get("warnings") or []:
            warnings.append("%s: %s" % (path, w))
        plugins.append(plugin)

    return {"ok": not errors, "plugins": plugins, "errors": errors, "warnings": warnings}


def list_plugins(plugins_dir=None, max_plugins=MAX_PLUGINS):
    """List of valid plugins (same contract as validate)."""
    return validate(plugins_dir=plugins_dir, max_plugins=max_plugins)


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="gama_plugins", description="GAMA plugins skener/validator (stdlib)"
    )
    ap.add_argument("action", choices=["list", "validate"])
    ap.add_argument("--json", action="store_true", help="masinski izlaz")
    ap.add_argument("--dir", default=None, help="alternativni plugins direktorij")
    a = ap.parse_args(argv)

    report = validate(a.dir) if a.action == "validate" else list_plugins(a.dir)

    if a.json:
        print(json.dumps(report, ensure_ascii=False))
    else:
        for p in report["plugins"]:
            print("%-16s %-10s hooks=%d" % (
                p["name"], p["version"], len(p["hooks"])))
        if report["errors"]:
            for e in report["errors"]:
                print("GRESKA: %s" % e)
        for w in report.get("warnings") or []:
            print("UPOZORENJE: %s" % w)
        print("ukupno=%d greske=%d ok=%s" % (
            len(report["plugins"]), len(report["errors"]), report["ok"]))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
