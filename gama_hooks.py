#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""HOOK EVENT BUS for ~/.gamacode (stdlib only).

Loads hooks from <plugins_root>/*/plugin.json (field "hooks": [{"event", "cmd"}])
and runs them for the lifecycle like Claude Code:

    session_start, user_prompt, before_tool, after_tool,
    response_end, error, compact, pre_commit, post_commit,
    PostToolUseFailure, PermissionRequest, PreCompact, PostCompact,
    SubagentStart, SubagentStop, Notification, SessionEnd

Security:
  - subprocess WITHOUT shell=True (cmd list or string -> shlex.split),
  - JSON payload on stdin, cwd = plugin folder,
  - env cleaned of GAMA secrets (all GAMA* keys are removed),
  - output capped at MAX_OUTPUT bytes.

Claude parity semantics:
  - exit code 2 on before_tool / PermissionRequest -> blocked, reason from stderr,
  - JSON stdout: {"permissionDecision":"deny"} -> blocked,
    "ask" -> decision="ask", "allow" -> decision="allow",
    "updatedInput" -> updated_input, "systemMessage" -> system,
    "continue": false -> stop_loop,
    {"block": true, "reason": "..."} -> blocked (old semantics).

Does not touch gama_harness.py and does not restart the service.

Examples:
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
import signal
import subprocess
import sys
import time

PLUGINS_ROOT = os.path.expanduser(
    os.environ.get("GAMA_PLUGINS_DIR") or os.environ.get("GAMA_PLUGIN_DIR") or "~/.gamacode/plugins")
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

BLOCK_EVENTS = ("before_tool", "PermissionRequest")

_SECRET_MARKERS = ("TOKEN", "SECRET", "PASSWORD", "PASSWD", "API_KEY", "APIKEY", "PRIVATE")


def is_valid_event(event):
    """True if event is in EVENTS."""
    return isinstance(event, str) and event in EVENTS


def _safe_argv_token(tok):
    t = str(tok or "")
    if not t or "\x00" in t or "\n" in t or "\r" in t:
        return False
    if os.path.isabs(t) or t.startswith("\\\\"):
        return False
    if re.match(r"^[A-Za-z]:[\\/]", t):
        return False
    if ".." in re.split(r"[\\/]+", t):
        return False
    if t.startswith("~"):
        return False
    return True


_SHELL_INTERP = {"sh", "bash", "dash", "zsh", "ksh", "cmd", "cmd.exe", "powershell", "powershell.exe", "pwsh"}


def _is_safe_rel(cmd):
    """True if hook cmd is a relative program/path (string is shlex-parsed first)."""
    if not isinstance(cmd, str) or not cmd.strip():
        return False
    try:
        argv = shlex.split(cmd)
    except Exception:
        return False
    if not argv or not _safe_argv_token(argv[0]):
        return False
    base = os.path.basename(argv[0]).lower()
    if base in _SHELL_INTERP:
        return False
    return True


def _validate_hook_cmd(cmd, plugin_dir=None):
    if isinstance(cmd, str):
        try:
            argv = shlex.split(cmd)
        except Exception:
            return False
        if not argv or not _safe_argv_token(argv[0]):
            return False
        base = os.path.basename(argv[0]).lower()
        if base in _SHELL_INTERP:
            return False
        return bool(argv)
    if isinstance(cmd, list):
        if not cmd or not all(isinstance(x, str) and x for x in cmd):
            return False
        if not _safe_argv_token(cmd[0]):
            return False
        base = os.path.basename(cmd[0]).lower()
        if base in _SHELL_INTERP:
            return False
        for arg in cmd[1:]:
            if any(ord(ch) < 32 for ch in arg):
                return False
        return True
    return False


def _clean_env(base=None):
    """Copy of env without GAMA secrets (GAMA* + token/secret/password keys)."""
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
    """Cap text to limit bytes (without splitting a character in half)."""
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
    if t != t or t <= 0:
        return float(TIMEOUT_DEFAULT)
    return min(t, float(TIMEOUT_MAX))


def _load_plugin_hooks(path):
    """Return (name, dir, [{"event","cmd"}, ...]) for one plugin.json."""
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
    if os.path.basename(os.path.dirname(os.path.abspath(path))) != name.strip():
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
        if not _validate_hook_cmd(cmd, plugin_dir):
            continue
        of = hook.get("on_failure")
        if of is None:
            of = hook.get("onFailure")
        if isinstance(of, str):
            of = of.strip().lower()
            if of not in ("block", "warn", "ignore", ""):
                of = ""
        else:
            of = ""
        clean.append({"event": event, "cmd": cmd, "on_failure": of})
    return name.strip(), plugin_dir, clean


def load_hooks(plugins_root=None):
    """{event: [{"plugin", "cmd", "dir"}, ...]} iz svih plugin.json."""
    root = plugins_root or PLUGINS_ROOT
    result = {event: [] for event in EVENTS}
    try:
        import gama_safemode as _sfm
        if _sfm.safe_mode_enabled():
            return result
    except Exception:
        pass
    try:
        disabled = set()
        try:
            dp = os.path.join(root, "_plugins_disabled.json")
            if os.path.isfile(dp) and not os.path.islink(dp):
                with open(dp, encoding="utf-8") as _df:
                    _dd = json.load(_df)
                if isinstance(_dd, dict):
                    _dd = _dd.get("disabled") or []
                disabled = {str(x) for x in (_dd or [])}
        except Exception:
            disabled = set()
        paths = []
        for _p in sorted(glob.glob(os.path.join(root, "*", "plugin.json"))):
            try:
                _dir = os.path.dirname(_p)
                if os.path.islink(_dir) or os.path.islink(_p):
                    continue
                _folder = os.path.basename(_dir)
                if _folder in disabled:
                    continue
                paths.append(_p)
            except Exception:
                continue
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
                {"plugin": name, "cmd": hook["cmd"], "dir": plugin_dir,
                 "on_failure": hook.get("on_failure") or ""}
            )
            total += 1
            if total >= MAX_HOOKS:
                return result
    return result


def _resolve_argv(cmd, plugin_dir):
    """Convert cmd (list or string) to argv; relative program from plugin folder."""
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
    """Return dict from JSON stdout/stderr text or None."""
    raw = (text or "").strip()
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def _hook_specific(data):
    """Claude hookSpecificOutput dict (if present)."""
    nested = data.get("hookSpecificOutput")
    return nested if isinstance(nested, dict) else {}


def _permission_decision(data):
    """permissionDecision from top-level or hookSpecificOutput (lowercase)."""
    for src in (data, _hook_specific(data)):
        val = src.get("permissionDecision")
        if isinstance(val, str) and val.strip():
            return val.strip().lower()
    return None


def _updated_input(data):
    """updatedInput dict from top-level or hookSpecificOutput."""
    for src in (data, _hook_specific(data)):
        val = src.get("updatedInput")
        if isinstance(val, dict):
            return val
    return None


def _block_reason(data):
    """Reason from JSON block (top-level or hookSpecificOutput)."""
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
    """Run one hook; return (entry, errors, effects)."""
    name = hook["plugin"]
    entry = {"plugin": name, "rc": None, "ms": 0}
    errors = []
    effects = {"block": False, "reason": None, "decision": None,
               "updated_input": None, "system": None, "stop_loop": False}

    _of_block = str(hook.get("on_failure") or "").strip().lower() == "block"
    def _fail_effects(msg):
        if _of_block or event in BLOCK_EVENTS:
            effects["block"] = True
            effects["reason"] = msg
            effects["decision"] = "deny"
        return effects

    try:
        argv = _resolve_argv(hook["cmd"], hook["dir"])
    except Exception as e:
        errors.append("%s: neispravan cmd (%s)" % (name, e))
        _fail_effects("hook failed: invalid cmd")
        return entry, errors, effects, False

    started = time.monotonic()
    try:
        proc = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            cwd=hook["dir"],
            env=env,
            shell=False,
            start_new_session=True,
        )
        try:
            _out, _err = proc.communicate(stdin_data, timeout=timeout)
            proc.stdout = _out
            proc.stderr = _err
            proc.returncode = proc.returncode
        except subprocess.TimeoutExpired:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            try:
                proc.communicate(timeout=2)
            except Exception:
                pass
            raise
    except subprocess.TimeoutExpired:
        elapsed = int((time.monotonic() - started) * 1000)
        entry.update({"rc": None, "ms": elapsed, "timeout": True})
        errors.append("%s: timeout poslije %.2fs" % (name, timeout))
        _fail_effects("hook timeout (%.2fs)" % timeout)
        return entry, errors, effects, True
    except FileNotFoundError as e:
        elapsed = int((time.monotonic() - started) * 1000)
        entry.update({"rc": None, "ms": elapsed})
        errors.append("%s: program nije pronaden (%s)" % (name, e))
        _fail_effects("hook program not found")
        return entry, errors, effects, True
    except Exception as e:
        elapsed = int((time.monotonic() - started) * 1000)
        entry.update({"rc": None, "ms": elapsed})
        errors.append("%s: greska (%s: %s)" % (name, e.__class__.__name__, e))
        _fail_effects("hook error: %s" % e.__class__.__name__)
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
        if data.get("block"):
            effects["block"] = True
            effects["reason"] = _block_reason(data) or "blocked"
        if perm == "deny":
            effects["block"] = True
            effects["reason"] = _block_reason(data) or "denied by hook"
            effects["decision"] = "deny"
        elif perm in ("ask", "allow"):
            effects["decision"] = perm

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
    if proc.returncode != 0 and (_of_block or event in BLOCK_EVENTS):
        reason = (proc.stderr or "").strip() or effects["reason"] or ("hook failed rc=%d" % proc.returncode)
        effects["block"] = True
        effects["reason"] = reason
        effects["decision"] = "deny"

    return entry, errors, effects, True


def emit(event, payload=None, plugins_root=None, timeout=TIMEOUT_DEFAULT):
    """Run all hooks for `event`.

    Returns {"ok", "ran", "errors", "blocked", "reason", "decision",
           "updated_input", "system", "stop_loop"}.
    Unknown event -> ok False (without execution).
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
        _payload = payload if payload is not None else {}
        if isinstance(_payload, dict):
            _payload = dict(_payload)
            if not _payload.get("agent_id"):
                _aid = str(os.environ.get("GAMA_AGENT_ID") or "").strip()
                if not _aid:
                    _sub = _payload.get("sub_sid") or _payload.get("subagent_id")
                    if _sub:
                        _aid = "subagent:%s" % str(_sub)[:100]
                    elif _payload.get("sid"):
                        _aid = str(_payload.get("sid"))[:100]
                    else:
                        _aid = "main"
                _payload["agent_id"] = _aid[:120]
        stdin_data = json.dumps(_payload, ensure_ascii=False, default=str)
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
        if effects["decision"] is not None:
            _rank = {"allow": 0, "ask": 1, "deny": 2}
            if decision is None or _rank.get(effects["decision"], 0) > _rank.get(decision, 0):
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
