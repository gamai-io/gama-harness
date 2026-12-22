#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""HOOK EVENT BUS za /opt/gama-harness (samo stdlib).

Ucitava hooks iz <plugins_root>/*/plugin.json (polje "hooks": [{"event", "cmd"}])
i pokrece ih za zivotni ciklus kao Claude Code:

    session_start, user_prompt, before_tool, after_tool,
    response_end, error, compact, pre_commit, post_commit,
    PostToolUseFailure, PermissionRequest, PreCompact, PostCompact,
    SubagentStart, SubagentStop, Notification, SessionEnd

Sigurnost:
  - subprocess BEZ shell=True (cmd lista ili string -> shlex.split),
  - JSON payload na stdin, cwd = folder plugina,
  - env ociscen od GAMA tajni (svi GAMA* kljucevi se uklanjaju),
  - izlaz kapeiran na MAX_OUTPUT bajtova.

Claude parity semantika:
  - exit code 2 na before_tool / PermissionRequest -> blocked, reason iz stderr,
  - JSON stdout: {"permissionDecision":"deny"} -> blocked,
    "ask" -> decision="ask", "allow" -> decision="allow",
    "updatedInput" -> updated_input, "systemMessage" -> system,
    "continue": false -> stop_loop,
    {"block": true, "reason": "..."} -> blocked (stara semantika).

Ne dira gama_harness.py i ne restartuje servis.

Primjeri:
    python3 gama_hooks.py list --json
    python3 gama_hooks.py emit before_tool --payload '{"tool":"read"}' --json
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shlex
import subprocess
import sys
import time

PLUGINS_ROOT = os.environ.get("GAMA_PLUGINS_DIR", "/opt/gama-harness/plugins")
TIMEOUT_DEFAULT = 2
TIMEOUT_MAX = 10
MAX_OUTPUT = 10_000
MAX_PLUGINS = 50
MAX_HOOKS = 500

EVENTS = (
    "session_start",
    "user_prompt",
    "before_tool",
    "after_tool",
    "response_end",
    "error",
    "compact",
    "pre_commit",
    "post_commit",
    "PostToolUseFailure",
    "PermissionRequest",
    "PreCompact",
    "PostCompact",
    "SubagentStart",
    "SubagentStop",
    "Notification",
    "SessionEnd",
)

# Eventi gdje exit code 2 znaci blokadu (Claude Code PreToolUse / PermissionRequest).
BLOCK_EVENTS = ("before_tool", "PermissionRequest")

_SECRET_MARKERS = ("TOKEN", "SECRET", "PASSWORD", "PASSWD", "API_KEY", "APIKEY", "PRIVATE")


def is_valid_event(event):
    """True ako je event u EVENTS."""
    return isinstance(event, str) and event in EVENTS


def _is_safe_rel(cmd):
    """True ako je cmd neprazna relativna putanja bez apsolutnih/.. segmenata."""
    if not isinstance(cmd, str) or not cmd.strip():
        return False
    c = cmd.strip()
    if os.path.isabs(c) or c.startswith("\\\\"):
        return False
    if re.match(r"^[A-Za-z]:[\\/]", c):
        return False
    parts = re.split(r"[\\/]+", c)
    return ".." not in parts


def _clean_env(base=None):
    """Kopija env-a bez GAMA tajni (GAMA* + token/secret/password kljucevi)."""
    src = os.environ if base is None else base
    clean = {}
    for key, val in src.items():
        up = key.upper()
        if up.startswith("GAMA"):
            continue
        if any(marker in up for marker in _SECRET_MARKERS):
            continue
        clean[key] = val
    return clean


def _cap(text, limit=MAX_OUTPUT):
    """Kapeiraj tekst na limit bajtova (bez lomljenja na pola karaktera)."""
    if not text:
        return ""
    data = text.encode("utf-8", "replace")
    if len(data) <= limit:
        return text
    return data[:limit].decode("utf-8", "ignore")


def _clamp_timeout(value):
    """Timeout u sekundama: default 2, minimum >0, maksimum TIMEOUT_MAX (10)."""
    try:
        t = float(value)
    except (TypeError, ValueError):
        return float(TIMEOUT_DEFAULT)
    if t != t or t <= 0:  # NaN ili nepozitivan
        return float(TIMEOUT_DEFAULT)
    return min(t, float(TIMEOUT_MAX))


def _load_plugin_hooks(path):
    """Vrati (name, dir, [{"event","cmd"}, ...]) za jedan plugin.json."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        return None
    hooks = data.get("hooks", [])
    if not isinstance(hooks, list):
        return None
    plugin_dir = os.path.dirname(os.path.abspath(path))
    clean = []
    for hook in hooks:
        if not isinstance(hook, dict):
            continue
        event = hook.get("event")
        cmd = hook.get("cmd")
        if not is_valid_event(event):
            continue
        if isinstance(cmd, str):
            if not _is_safe_rel(cmd):
                continue
        elif isinstance(cmd, list):
            if not cmd or not all(isinstance(x, str) and x for x in cmd):
                continue
        else:
            continue
        clean.append({"event": event, "cmd": cmd})
    return name.strip(), plugin_dir, clean


def load_hooks(plugins_root=None):
    """{event: [{"plugin", "cmd", "dir"}, ...]} iz svih plugin.json."""
    root = plugins_root or PLUGINS_ROOT
    result = {event: [] for event in EVENTS}
    try:
        paths = sorted(glob.glob(os.path.join(root, "*", "plugin.json")))
    except Exception:
        return result

    total = 0
    for path in paths[:MAX_PLUGINS]:
        loaded = _load_plugin_hooks(path)
        if not loaded:
            continue
        name, plugin_dir, hooks = loaded
        for hook in hooks:
            result[hook["event"]].append(
                {"plugin": name, "cmd": hook["cmd"], "dir": plugin_dir}
            )
            total += 1
            if total >= MAX_HOOKS:
                return result
    return result


def _resolve_argv(cmd, plugin_dir):
    """Pretvori cmd (lista ili string) u argv; relativni program iz plugin foldera."""
    if isinstance(cmd, list):
        argv = list(cmd)
    elif isinstance(cmd, str):
        argv = shlex.split(cmd)
    else:
        raise ValueError("cmd mora biti lista ili string")
    if not argv:
        raise ValueError("prazan cmd")
    first = argv[0]
    if _is_safe_rel(first):
        candidate = os.path.join(plugin_dir, first)
        if os.path.exists(candidate):
            argv[0] = candidate
    return argv


def _parse_json(text):
    """Vrati dict iz JSON stdout/stderr teksta ili None."""
    raw = (text or "").strip()
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def _hook_specific(data):
    """Claude hookSpecificOutput dict (ako postoji)."""
    nested = data.get("hookSpecificOutput")
    return nested if isinstance(nested, dict) else {}


def _permission_decision(data):
    """permissionDecision iz top-levela ili hookSpecificOutput (lowercase)."""
    for src in (data, _hook_specific(data)):
        val = src.get("permissionDecision")
        if isinstance(val, str) and val.strip():
            return val.strip().lower()
    return None


def _updated_input(data):
    """updatedInput dict iz top-levela ili hookSpecificOutput."""
    for src in (data, _hook_specific(data)):
        val = src.get("updatedInput")
        if isinstance(val, dict):
            return val
    return None


def _block_reason(data):
    """Reason iz JSON blokade (top-level ili hookSpecificOutput)."""
    for src in (data, _hook_specific(data)):
        for key in ("permissionDecisionReason", "reason"):
            val = src.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
    return None


def _extract_block(stdout, stderr):
    """Stara semantika: JSON {"block": true, ...} -> reason, inace None."""
    for raw in (stdout, stderr):
        data = _parse_json(raw)
        if data is not None and data.get("block"):
            return _block_reason(data) or "blocked"
    return None


def _run_hook(hook, event, stdin_data, timeout, env):
    """Pokreni jedan hook; vrati (entry, errors, effects)."""
    name = hook["plugin"]
    entry = {"plugin": name, "rc": None, "ms": 0}
    errors = []
    effects = {"block": False, "reason": None, "decision": None,
               "updated_input": None, "system": None, "stop_loop": False}

    try:
        argv = _resolve_argv(hook["cmd"], hook["dir"])
    except Exception as e:
        errors.append("%s: neispravan cmd (%s)" % (name, e))
        return entry, errors, effects, False

    started = time.monotonic()
    try:
        proc = subprocess.run(
            argv,
            input=stdin_data,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=hook["dir"],
            env=env,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        elapsed = int((time.monotonic() - started) * 1000)
        entry.update({"rc": None, "ms": elapsed, "timeout": True})
        errors.append("%s: timeout poslije %.2fs" % (name, timeout))
        return entry, errors, effects, True
    except FileNotFoundError as e:
        elapsed = int((time.monotonic() - started) * 1000)
        entry.update({"rc": None, "ms": elapsed})
        errors.append("%s: program nije pronaden (%s)" % (name, e))
        return entry, errors, effects, True
    except Exception as e:
        elapsed = int((time.monotonic() - started) * 1000)
        entry.update({"rc": None, "ms": elapsed})
        errors.append("%s: greska (%s: %s)" % (name, e.__class__.__name__, e))
        return entry, errors, effects, True

    elapsed = int((time.monotonic() - started) * 1000)
    stdout = _cap(proc.stdout)
    stderr = _cap(proc.stderr)
    entry.update({"rc": proc.returncode, "ms": elapsed})
    if stdout:
        entry["stdout"] = stdout
    if stderr:
        entry["stderr"] = stderr
    if proc.returncode != 0:
        errors.append("%s: rc=%d" % (name, proc.returncode))

    data = _parse_json(proc.stdout)
    if data is not None:
        perm = _permission_decision(data)
        if perm == "deny":
            effects["block"] = True
            effects["reason"] = _block_reason(data) or "denied by hook"
            effects["decision"] = "deny"
        elif perm in ("ask", "allow"):
            effects["decision"] = perm
        elif data.get("block"):
            effects["block"] = True
            effects["reason"] = _block_reason(data) or "blocked"

        upd = _updated_input(data)
        if upd is not None:
            effects["updated_input"] = dict(upd)

        sysmsg = data.get("systemMessage")
        if isinstance(sysmsg, str) and sysmsg.strip():
            effects["system"] = sysmsg.strip()

        if data.get("continue") is False:
            effects["stop_loop"] = True

    if proc.returncode == 2 and event in BLOCK_EVENTS:
        reason = (proc.stderr or "").strip() or effects["reason"] or "exit code 2"
        effects["block"] = True
        effects["reason"] = reason

    return entry, errors, effects, True


def emit(event, payload=None, plugins_root=None, timeout=TIMEOUT_DEFAULT):
    """Pokruni sve hookove za `event`.

    Vraca {"ok", "ran", "errors", "blocked", "reason", "decision",
           "updated_input", "system", "stop_loop"}.
    Nepoznat event -> ok False (bez izvrsavanja).
    """
    def _fail(msg):
        return {
            "ok": False,
            "ran": [],
            "errors": [msg],
            "blocked": False,
            "reason": None,
            "decision": None,
            "updated_input": None,
            "system": None,
            "stop_loop": False,
        }

    if not is_valid_event(event):
        return _fail("nepoznat event %r (dozvoljeno: %s)"
                     % (event, ",".join(EVENTS)))

    try:
        stdin_data = json.dumps(payload if payload is not None else {},
                                ensure_ascii=False, default=str)
    except Exception as e:
        return _fail("payload nije JSON-serijalizabilan: %s" % e)

    hooks = load_hooks(plugins_root=plugins_root).get(event, [])
    env = _clean_env()
    timeout = _clamp_timeout(timeout)

    ran = []
    errors = []
    blocked = False
    block_reason = None
    decision = None
    updated_input = None
    system_parts = []
    stop_loop = False

    for hook in hooks:
        hook["dir"] = hook.get("dir") or plugins_root or PLUGINS_ROOT
        entry, errs, effects, executed = _run_hook(
            hook, event, stdin_data, timeout, env
        )
        errors.extend(errs)
        if executed:
            ran.append(entry)

        if effects["block"] and not blocked:
            blocked = True
            block_reason = effects["reason"] or "blocked"
        if decision is None and effects["decision"] is not None:
            decision = effects["decision"]
        if effects["updated_input"] is not None:
            if updated_input is None:
                updated_input = dict(effects["updated_input"])
            else:
                updated_input.update(effects["updated_input"])
        if effects["system"]:
            system_parts.append(effects["system"])
        if effects["stop_loop"]:
            stop_loop = True

    return {
        "ok": not errors,
        "ran": ran,
        "errors": errors,
        "blocked": blocked,
        "reason": block_reason,
        "decision": decision,
        "updated_input": updated_input,
        "system": "\n".join(system_parts) if system_parts else None,
        "stop_loop": stop_loop,
    }


def _cmd_list(args):
    mapping = load_hooks(plugins_root=args.plugins_root)
    if args.json:
        print(json.dumps(mapping, ensure_ascii=False))
        return 0
    total = 0
    for event in EVENTS:
        hooks_for_event = mapping.get(event, [])
        print("%-18s hooks=%d" % (event, len(hooks_for_event)))
        for hook in hooks_for_event:
            print("  - %-16s %s" % (hook["plugin"], hook["cmd"]))
        total += len(hooks_for_event)
    print("ukupno=%d" % total)
    return 0


def _cmd_emit(args):
    if not args.event:
        print("GRESKA: emit trazi <event>", file=sys.stderr)
        return 2
    if not is_valid_event(args.event):
        print(
            "GRESKA: nepoznat event %r (dozvoljeno: %s)"
            % (args.event, ",".join(EVENTS)),
            file=sys.stderr,
        )
        return 2
    try:
        payload = json.loads(args.payload) if args.payload else {}
    except Exception as e:
        print("GRESKA: --payload nije ispravan JSON (%s)" % e, file=sys.stderr)
        return 2

    report = emit(
        args.event,
        payload,
        plugins_root=args.plugins_root,
        timeout=args.timeout,
    )
    if args.json:
        print(json.dumps(report, ensure_ascii=False))
    else:
        print("event=%s ok=%s blocked=%s pokrenuto=%d greske=%d" % (
            args.event, report["ok"], report["blocked"],
            len(report["ran"]), len(report["errors"])))
        for entry in report["ran"]:
            print("  - %-16s rc=%s ms=%s" % (
                entry["plugin"], entry["rc"], entry["ms"]))
        if report["blocked"]:
            print("  BLOCK: %s" % report["reason"])
        if report["decision"]:
            print("  DECISION: %s" % report["decision"])
        if report["updated_input"] is not None:
            print("  UPDATED_INPUT: %s" % json.dumps(report["updated_input"], ensure_ascii=False))
        if report["system"]:
            print("  SYSTEM: %s" % report["system"])
        if report["stop_loop"]:
            print("  STOP_LOOP: true")
        for err in report["errors"]:
            print("  GRESKA: %s" % err)
    return 0 if report["ok"] and not report["blocked"] else 1


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="gama_hooks", description="GAMA hook event bus (stdlib)"
    )
    ap.add_argument("action", choices=["list", "emit"])
    ap.add_argument("event", nargs="?", help="event za emit")
    ap.add_argument("--payload", default="{}", help="JSON payload (default {})")
    ap.add_argument("--plugins-root", default=None,
                    help="korijen plugins foldera (default %s)" % PLUGINS_ROOT)
    ap.add_argument("--timeout", type=float, default=TIMEOUT_DEFAULT,
                    help="timeout po hooku u sekundama (default %d, max %d)"
                         % (TIMEOUT_DEFAULT, TIMEOUT_MAX))
    ap.add_argument("--json", action="store_true", help="masinski izlaz")
    args = ap.parse_args(argv)

    if args.action == "list":
        return _cmd_list(args)
    return _cmd_emit(args)


if __name__ == "__main__":
    sys.exit(main())
