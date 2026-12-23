#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PLUGINS scanner/validator for /opt/gama-harness/plugins.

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

PLUGINS_DIR = os.environ.get("GAMA_PLUGINS_DIR", "/opt/gama-harness/plugins")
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
    """Return (plugin_dict, [errors]) for a single plugin.json."""
    errors = []
    if not isinstance(data, dict):
        return None, ["plugin.json mora biti objekat"]

    name = data.get("name")
    version = data.get("version")
    hooks = data.get("hooks", [])

    if not isinstance(name, str) or not name.strip():
        errors.append("name nedostaje ili nije string")
    elif "/" in name or "\\" in name or ".." in name:
        errors.append("name sadrzi putanju (nedozvoljeno)")

    if not isinstance(version, str) or not version.strip():
        errors.append("version nedostaje ili nije string")

    if not isinstance(hooks, list):
        errors.append("hooks mora biti lista")
        hooks = []

    clean_hooks = []
    for i, hook in enumerate(hooks):
        if not isinstance(hook, dict):
            errors.append("hook[%d] nije objekat" % i)
            continue
        event = hook.get("event")
        cmd = hook.get("cmd")
        if event not in HOOK_EVENTS:
            errors.append(
                "hook[%d] event %r nije dozvoljen (%s)"
                % (i, event, "|".join(HOOK_EVENTS))
            )
        if not _is_safe_rel(cmd):
            errors.append("hook[%d] cmd nije sigurna relativna putanja: %r" % (i, cmd))
        if event in HOOK_EVENTS and _is_safe_rel(cmd):
            clean_hooks.append({"event": event, "cmd": cmd})

    if errors:
        return None, errors
    return {"name": name, "version": version, "hooks": clean_hooks}, []


def validate(plugins_dir=None, max_plugins=MAX_PLUGINS):
    """{ok, plugins:[{name,version,hooks}], errors:[...]}."""
    root = plugins_dir or PLUGINS_DIR
    plugins = []
    errors = []
    try:
        paths = sorted(glob.glob(os.path.join(root, "*", "plugin.json")))
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "plugins": [], "errors": ["%s: %s" % (root, e)]}

    for path in paths[:max_plugins]:
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception as e:  # noqa: BLE001
            errors.append("%s: neispravan JSON (%s)" % (path, e.__class__.__name__))
            continue
        plugin, perr = _validate_one(data)
        if perr:
            errors.extend("%s: %s" % (path, msg) for msg in perr)
            continue
        plugins.append(plugin)

    return {"ok": not errors, "plugins": plugins, "errors": errors}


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
        print("ukupno=%d greske=%d ok=%s" % (
            len(report["plugins"]), len(report["errors"]), report["ok"]))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
