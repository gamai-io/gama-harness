#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GAMA plugin CLI (stdlib): list | check/validate | details | install | remove | scaffold.

Read-only commands (list/check) default to ~/.gamacode/plugins.
Mutating commands (install/remove/scaffold) REQUIRE an explicit --root.
Exit codes: 0 ok, 1 validation/refusal, 2 usage/operational error.
Never executes plugin code; never restarts the harness service.

Packaged as top-level module (entry point ``gama-plugin``); also runnable as
``python3 gama_plugin_cli.py`` or ``python3 -m gama_plugin_cli``.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import gama_plugin_sdk as sdk  # noqa: E402

DEFAULT_ROOT = sdk.DEFAULT_PLUGINS_ROOT


def _safe_error(exc):
    text = str(exc) or exc.__class__.__name__
    text = "".join(" " if ord(ch) < 32 or ord(ch) == 127 else ch for ch in text)
    return text[:300]


def _emit(payload, as_json, human_lines):
    if as_json:
        print(json.dumps(payload, ensure_ascii=False))
    else:
        for line in human_lines:
            print(line)


def _add_common(sp, root_default=None):
    sp.add_argument("--root", default=root_default,
                    help="plugins directory" + (" (default: %s)" % DEFAULT_ROOT if root_default else " (required)"))
    sp.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                    help="machine-readable JSON output")


def _cmd_list(args):
    root = args.root or DEFAULT_ROOT
    try:
        reports = sdk.list_plugins(root)
    except Exception as exc:
        err = _safe_error(exc)
        _emit({"ok": False, "command": "list", "root": root, "errors": [err]},
              args.json, ["ERROR: %s" % err])
        return 2
    invalid = [r for r in reports if not r.get("valid")]
    errors = ["%s: %s" % (r.get("name"), "; ".join(r.get("errors") or [])) for r in invalid]
    payload = {
        "ok": not invalid,
        "command": "list",
        "root": os.path.abspath(root),
        "count": len(reports),
        "valid": len(reports) - len(invalid),
        "invalid": len(invalid),
        "plugins": reports,
        "errors": errors,
    }
    lines = []
    for r in reports:
        status = "ok" if r.get("valid") else "INVALID"
        lines.append("%-12s %-10s %-16s tools=%d %s" % (
            status, r.get("name") or "?", r.get("version") or "-", r.get("tool_count") or 0,
            "" if r.get("valid") else "; ".join(r.get("errors") or [])))
    lines.append("total=%d valid=%d invalid=%d root=%s" % (
        len(reports), payload["valid"], len(invalid), payload["root"]))
    _emit(payload, args.json, lines)
    return 0 if not invalid else 1


def _resolve_check_target(target, root):
    if os.path.lexists(target) or os.path.isabs(target) or os.sep in target or "/" in target:
        return target
    candidate = os.path.join(root, target)
    if os.path.lexists(candidate):
        return candidate
    return target


def _strict_view(report, strict):
    """Return a copy of a plugin report; in strict mode warnings are failures."""
    rep = dict(report)
    warns = list(rep.get("warnings") or [])
    if strict:
        rep["strict"] = True
        if warns:
            rep["warnings_as_errors"] = list(warns)
            rep["valid"] = False
            rep["ok"] = False
            errs = list(rep.get("errors") or [])
            for w in warns:
                errs.append("strict warning: %s" % w)
            rep["errors"] = errs
    return rep


def _cmd_check(args):
    root = args.root or DEFAULT_ROOT
    target = args.target
    strict = bool(getattr(args, "strict", False))
    cmd_name = "validate" if getattr(args, "command", "") == "validate" else "check"
    if target:
        path = _resolve_check_target(target, root)
        if not os.path.lexists(path):
            err = "plugin path not found: %s" % path[-160:]
            _emit({"ok": False, "command": cmd_name, "root": root, "errors": [err]},
                  args.json, ["ERROR: %s" % err])
            return 2
        report = _strict_view(sdk.check_plugin(path), strict)
        report["command"] = cmd_name
        report["strict"] = strict
        lines = ["%s %s (%s) tools=%d" % (
            "ok" if report.get("valid") else "INVALID", report.get("name") or "?",
            report.get("version") or "-", report.get("tool_count") or 0)]
        for e in report.get("errors") or []:
            lines.append("ERROR: %s" % e)
        _emit(report, args.json, lines)
        return 0 if report.get("valid") else 1
    try:
        reports = sdk.list_plugins(root)
    except Exception as exc:
        err = _safe_error(exc)
        _emit({"ok": False, "command": cmd_name, "root": root, "errors": [err]},
              args.json, ["ERROR: %s" % err])
        return 2
    reports = [_strict_view(r, strict) for r in reports]
    invalid = [r for r in reports if not r.get("valid")]
    errors = ["%s: %s" % (r.get("name"), "; ".join(r.get("errors") or [])) for r in invalid]
    payload = {
        "ok": not invalid,
        "command": cmd_name,
        "strict": strict,
        "root": os.path.abspath(root),
        "count": len(reports),
        "valid": len(reports) - len(invalid),
        "invalid": len(invalid),
        "plugins": reports,
        "errors": errors,
    }
    lines = []
    for r in reports:
        status = "ok" if r.get("valid") else "INVALID"
        lines.append("%-12s %-16s tools=%d %s" % (
            status, r.get("name") or "?", r.get("tool_count") or 0,
            "" if r.get("valid") else "; ".join(r.get("errors") or [])))
    lines.append("total=%d valid=%d invalid=%d%s root=%s" % (
        len(reports), payload["valid"], len(invalid),
        " strict=1" if strict else "", payload["root"]))
    _emit(payload, args.json, lines)
    return 0 if not invalid else 1


def _cmd_details(args):
    root = args.root or DEFAULT_ROOT
    target = args.target
    if target:
        path = _resolve_check_target(target, root)
        if not os.path.lexists(path):
            err = "plugin path not found: %s" % path[-160:]
            _emit({"ok": False, "command": "details", "root": root, "errors": [err]},
                  args.json, ["ERROR: %s" % err])
            return 2
        res = sdk.plugin_details(path)
        lines = ["%s %s (%s) tools=%d hooks=%d est_tokens=%d" % (
            "ok" if res.get("valid") else "INVALID", res.get("name") or "?",
            res.get("version") or "-", res.get("tool_count") or 0,
            res.get("hook_count") or 0, res.get("estimated_tokens") or 0)]
        lines.append("breakdown: description=%d tools=%d hooks=%d" % (
            (res.get("breakdown") or {}).get("description", 0),
            (res.get("breakdown") or {}).get("tools", 0),
            (res.get("breakdown") or {}).get("hooks", 0)))
        for e in res.get("errors") or []:
            lines.append("ERROR: %s" % e)
        _emit(res, args.json, lines)
        return 0 if res.get("valid") else 1
    try:
        reports = sdk.list_plugins(root)
    except Exception as exc:
        err = _safe_error(exc)
        _emit({"ok": False, "command": "details", "root": root, "errors": [err]},
              args.json, ["ERROR: %s" % err])
        return 2
    details = [sdk.plugin_details(r.get("path") or os.path.join(root, str(r.get("name") or "")))
               for r in reports if r.get("path") or r.get("name")]
    bad = [d for d in details if not d.get("valid")]
    total = sum(int(d.get("estimated_tokens") or 0) for d in details)
    payload = {
        "ok": not bad,
        "command": "details",
        "root": os.path.abspath(root),
        "count": len(details),
        "valid": len(details) - len(bad),
        "invalid": len(bad),
        "estimated_tokens": total,
        "plugins": details,
        "errors": ["%s: %s" % (d.get("name"), "; ".join(d.get("errors") or [])) for d in bad],
    }
    lines = []
    for d in details:
        lines.append("%-12s %-16s tools=%d hooks=%d est_tokens=%d" % (
            "ok" if d.get("valid") else "INVALID", d.get("name") or "?",
            d.get("tool_count") or 0, d.get("hook_count") or 0,
            d.get("estimated_tokens") or 0))
    lines.append("total=%d invalid=%d estimated_tokens=%d root=%s" % (
        len(details), len(bad), total, payload["root"]))
    _emit(payload, args.json, lines)
    return 0 if not bad else 1


def _cmd_install(args):
    if not args.root:
        err = "install requires explicit --root (refusing to write default plugins directory)"
        _emit({"ok": False, "command": "install", "errors": [err]}, args.json, ["ERROR: %s" % err])
        return 2
    res = sdk.install_plugin(args.src, args.root, force=bool(args.force))
    payload = dict(res)
    payload["command"] = "install"
    if payload.get("ok"):
        lines = ["installed %s -> %s (%d files, %d bytes)" % (
            payload.get("name"), payload.get("dest"), payload.get("files", 0), payload.get("bytes", 0))]
    else:
        lines = ["ERROR: %s" % "; ".join(payload.get("errors") or ["install failed"])]
    _emit(payload, args.json, lines)
    return 0 if payload.get("ok") else 1


def _cmd_remove(args):
    if not args.root:
        err = "remove requires explicit --root (refusing to touch default plugins directory)"
        _emit({"ok": False, "command": "remove", "errors": [err]}, args.json, ["ERROR: %s" % err])
        return 2
    res = sdk.remove_plugin(args.root, args.plugin_id)
    payload = dict(res)
    payload["command"] = "remove"
    if payload.get("ok"):
        lines = ["removed %s (%s)" % (payload.get("name"), payload.get("path"))]
    else:
        lines = ["ERROR: %s" % "; ".join(payload.get("errors") or ["remove failed"])]
    _emit(payload, args.json, lines)
    return 0 if payload.get("ok") else 1


def _cmd_scaffold(args):
    if not args.root:
        err = "scaffold requires explicit --root (refusing to write default plugins directory)"
        _emit({"ok": False, "command": "scaffold", "errors": [err]}, args.json, ["ERROR: %s" % err])
        return 2
    res = sdk.create_example_plugin(args.root, args.plugin_id, force=bool(args.force))
    payload = dict(res)
    payload["command"] = "scaffold"
    if payload.get("ok"):
        lines = ["scaffolded %s -> %s (%s)" % (
            payload.get("name"), payload.get("dir"), ", ".join(payload.get("files") or []))]
    else:
        lines = ["ERROR: %s" % "; ".join(payload.get("errors") or ["scaffold failed"])]
    _emit(payload, args.json, lines)
    return 0 if payload.get("ok") else 1


def build_parser():
    parser = argparse.ArgumentParser(
        prog="gama-plugin",
        description="GAMA plugin SDK CLI (stdlib; validation never executes plugin code)")
    parser.add_argument("--json", action="store_true", help="machine-readable JSON output")
    sub = parser.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("list", help="list/validate plugins under root (read-only)")
    _add_common(sp, root_default=DEFAULT_ROOT)
    sp.set_defaults(func=_cmd_list)

    sp = sub.add_parser("check", help="validate one plugin (path or id under root) or all under root")
    sp.add_argument("target", nargs="?", default=None, help="plugin dir, plugin.json path, or plugin id")
    sp.add_argument("--strict", action="store_true", help="treat warnings as errors (CI exit 1)")
    _add_common(sp, root_default=DEFAULT_ROOT)
    sp.set_defaults(func=_cmd_check)

    sp = sub.add_parser("validate", help="alias of check (supports --strict)")
    sp.add_argument("target", nargs="?", default=None, help="plugin dir, plugin.json path, or plugin id")
    sp.add_argument("--strict", action="store_true", help="treat warnings as errors (CI exit 1)")
    _add_common(sp, root_default=DEFAULT_ROOT)
    sp.set_defaults(func=_cmd_check)

    sp = sub.add_parser("details", help="static inventory + estimated token cost (no code execution)")
    sp.add_argument("target", nargs="?", default=None, help="plugin dir, plugin.json path, or plugin id")
    _add_common(sp, root_default=DEFAULT_ROOT)
    sp.set_defaults(func=_cmd_details)

    sp = sub.add_parser("install", help="copy a local plugin dir into <root>/<name>/ (requires --root)")
    sp.add_argument("src", help="source plugin directory containing plugin.json")
    _add_common(sp)
    sp.add_argument("--force", action="store_true", help="overwrite an existing plugin dir")
    sp.set_defaults(func=_cmd_install)

    sp = sub.add_parser("remove", help="delete <root>/<id>/ (requires --root)")
    sp.add_argument("plugin_id", help="plugin id (folder name)")
    _add_common(sp)
    sp.set_defaults(func=_cmd_remove)

    sp = sub.add_parser("scaffold", help="create an example plugin under <root>/<id>/ (requires --root)")
    sp.add_argument("plugin_id", help="new plugin id")
    _add_common(sp)
    sp.add_argument("--force", action="store_true", help="overwrite an existing plugin dir")
    sp.set_defaults(func=_cmd_scaffold)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "json") or args.json is None:
        args.json = False
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
