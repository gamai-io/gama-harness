# -*- coding: utf-8 -*-
"""Unified read-only diagnostics for GAMACODE (stdlib only).

Combines the typed-settings doctor from gama_config with runtime checks for
directories, MCP/plugin/hook configuration, sessions and prompt snapshots.
Never prints or returns secret values, never requires a provider API key and
never writes files.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def _level(ok, warn=False):
    return "OK" if ok else ("WARN" if warn else "FAIL")


def _version():
    try:
        p = os.path.join(HERE, "VERSION")
        if os.path.isfile(p):
            v = open(p, encoding="utf-8").read().strip()
            if v:
                return v
    except Exception:
        pass
    try:
        import importlib.metadata as _im
        return _im.version("gama-harness")
    except Exception:
        return "unknown"


def _base_checks(env_path=None):
    try:
        import gama_config as _gc
        checks = _gc.doctor_checks(env_path)
        if isinstance(checks, list):
            return [c for c in checks if isinstance(c, dict)]
    except Exception as e:
        return [{"level": "WARN", "label": "settings", "detail": "config doctor unavailable: %s" % type(e).__name__}]
    return []


def run_checks(env_path=None, config_only=False):
    """Return list of {'level': 'OK'|'WARN'|'FAIL', 'label': ..., 'detail': ...}."""
    checks = _base_checks(env_path)
    if config_only:
        return checks

    ver = _version()
    checks.append({"level": "OK", "label": "version", "detail": ver})

    py_ok = sys.version_info >= (3, 10)
    checks.append({"level": _level(py_ok), "label": "python",
                   "detail": "%d.%d.%d" % sys.version_info[:3]})

    try:
        import gama_safemode as _sfm
        sf_on = _sfm.safe_mode_enabled()
    except Exception:
        sf_on = False
    checks.append({"level": "OK", "label": "safe mode",
                   "detail": "enabled" if sf_on else "disabled"})

    home = os.path.expanduser("~")
    gdir = os.path.expanduser("~/.gamacode")
    writable = os.access(gdir if os.path.isdir(gdir) else home,
                         os.W_OK | os.X_OK)
    checks.append({"level": _level(writable), "label": "data dir",
                   "detail": "%s (%s)" % (gdir, "writable" if writable else "not writable")})

    # Providers: only presence/validity of config, never values.
    prov_paths = [os.path.expanduser(x) for x in (
        os.environ.get("GAMA_PROVIDERS_FILE") or "",
        "~/.gamacode/providers.json",
        os.path.join(os.getcwd(), "providers.json"),
    ) if x]
    prov_found = None
    prov_bad = None
    for p in prov_paths:
        if os.path.isfile(p):
            prov_found = p
            try:
                with open(p, encoding="utf-8") as f:
                    d = json.load(f)
                if not isinstance(d, (dict, list)):
                    prov_bad = p
            except Exception:
                prov_bad = p
            break
    if prov_bad:
        checks.append({"level": "FAIL", "label": "providers config",
                       "detail": "invalid JSON: %s" % prov_bad})
    elif prov_found:
        checks.append({"level": "OK", "label": "providers config",
                       "detail": "readable: %s" % prov_found})
    else:
        checks.append({"level": "WARN", "label": "providers config",
                       "detail": "providers.json not found (env keys may still be used)"})

    # MCP native registry / stdio config (read-only).
    mcp_cands = [os.path.expanduser(x) for x in (
        os.environ.get("GAMA_MCP_CONFIG") or "",
        "~/.gamacode/mcp_servers.json",
        os.path.expanduser("~/.gamacode/config/mcp_servers.json"),
        os.path.join(os.getcwd(), "mcp_servers.json"),
    ) if x]
    mcp_found = None
    mcp_err = None
    for p in mcp_cands:
        if os.path.isfile(p):
            mcp_found = p
            try:
                with open(p, encoding="utf-8") as f:
                    d = json.load(f)
                if not isinstance(d, (dict, list)):
                    mcp_err = "top-level JSON must be object/list"
            except Exception as e:
                mcp_err = type(e).__name__
            break
    if mcp_err:
        checks.append({"level": "FAIL", "label": "mcp config",
                       "detail": "%s: %s" % (mcp_found, mcp_err)})
    elif mcp_found:
        checks.append({"level": "OK", "label": "mcp config", "detail": "valid: %s" % mcp_found})
    else:
        checks.append({"level": "OK", "label": "mcp config", "detail": "none configured"})

    # Plugins: validate without executing plugin code.
    plugins_root = os.path.expanduser(
        os.environ.get("GAMA_PLUGIN_DIR") or os.environ.get("GAMA_PLUGINS_DIR")
        or "~/.gamacode/plugins")
    if os.path.isdir(plugins_root):
        try:
            import gama_plugin_sdk as _sdk
            reps = _sdk.list_plugins(plugins_root)
            bad = [r for r in reps if not r.get("valid")]
            if bad:
                checks.append({"level": "WARN", "label": "plugins",
                               "detail": "%d valid, %d invalid: %s" % (
                                   len(reps) - len(bad), len(bad),
                                   ", ".join(str(r.get("name") or "?") for r in bad[:5]))})
            else:
                checks.append({"level": "OK", "label": "plugins",
                               "detail": "%d valid" % len(reps)})
        except Exception as e:
            checks.append({"level": "WARN", "label": "plugins",
                           "detail": "cannot inspect: %s" % type(e).__name__})
    else:
        checks.append({"level": "OK", "label": "plugins", "detail": "none installed"})

    # Hooks event bus (plugin.json hooks).
    try:
        import gama_hooks as _hk
        mapping = _hk.load_hooks(plugins_root=plugins_root)
        total = sum(len(v or []) for v in (mapping or {}).values())
        checks.append({"level": "OK", "label": "hooks",
                       "detail": ("%d configured" % total) if not sf_on else "disabled by safe mode"})
    except Exception as e:
        checks.append({"level": "WARN", "label": "hooks", "detail": type(e).__name__})

    # Session/prompt-snapshot dirs (informational, no content read).
    sess_dir = os.path.expanduser(os.environ.get("GAMA_SESSIONS_DIR") or "~/.gamacode/sessions")
    snap_dir = os.path.expanduser(os.environ.get("GAMA_PROMPT_SNAPSHOT_DIR") or "~/.gamacode/prompt_snapshots")
    def _count(d):
        try:
            return len([x for x in os.listdir(d) if not x.startswith(".")])
        except Exception:
            return 0
    checks.append({"level": "OK", "label": "sessions",
                   "detail": "%d files (%s)" % (_count(sess_dir), sess_dir)})
    checks.append({"level": "OK", "label": "prompt snapshots",
                   "detail": "%d files" % _count(snap_dir)})

    # Sandbox helper presence (optional feature).
    sb = shutil.which("bwrap") or shutil.which("srt")
    checks.append({"level": "OK" if sb else "WARN", "label": "sandbox",
                   "detail": sb or "bwrap/srt not found on PATH (optional)"})
    return checks


def main(argv=None):
    args_in = list(sys.argv[1:] if argv is None else argv)
    if args_in and args_in[0] == "doctor":
        args_in = args_in[1:]
    ap = argparse.ArgumentParser(prog="gama-doctor",
                                 description="GAMACODE unified doctor (read-only, no secrets)")
    ap.add_argument("--env", default="/etc/gama-harness.env", help="harness env file")
    ap.add_argument("--json", action="store_true", help="JSON output")
    ap.add_argument("--config-only", action="store_true", help="only typed settings checks")
    args = ap.parse_args(args_in)
    checks = run_checks(args.env, config_only=args.config_only)
    if args.json:
        print(json.dumps(checks, ensure_ascii=False, indent=1))
    else:
        for c in checks:
            print("[%s] %s: %s" % (c.get("level"), c.get("label"), c.get("detail")))
    return 1 if any(c.get("level") == "FAIL" for c in checks) else 0


if __name__ == "__main__":
    sys.exit(main())
