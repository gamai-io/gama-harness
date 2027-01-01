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
TIMEOUT_MAX = 60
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


_SHELL_INTERP = {"sh", "bash", "dash", "zsh", "ksh", "cmd", "cmd.exe", "powershell", "powershell.exe", "pwsh",
                 "env", "busybox", "xargs", "setsid", "nohup", "timeout"}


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


def _validate_hook_cmd(cmd, plugin_dir=None, allow_abs=False):
    def _first_ok(tok):
        if allow_abs and os.path.isabs(tok):
            return os.path.isfile(tok) and os.access(tok, os.X_OK)
        return _safe_argv_token(tok)
    if isinstance(cmd, str):
        try:
            argv = shlex.split(cmd)
        except Exception:
            return False
        if not argv or not _first_ok(argv[0]):
            return False
        base = os.path.basename(argv[0]).lower()
        if base in _SHELL_INTERP:
            return False
        if any(any(ord(ch) < 32 for ch in arg) for arg in argv):
            return False
        return bool(argv)
    if isinstance(cmd, (list, tuple)):
        if not cmd or not all(isinstance(x, str) and x for x in cmd):
            return False
        if not _first_ok(cmd[0]):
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
        _matcher = str(hook.get("matcher") or "").strip()
        try:
            _to = _clamp_timeout(hook.get("timeout_s") or hook.get("timeout") or 0) if (hook.get("timeout_s") or hook.get("timeout")) else None
        except Exception:
            _to = None
        clean.append({"event": event, "cmd": cmd, "on_failure": of,
                      "matcher": _matcher, "timeout_s": _to})
    return name.strip(), plugin_dir, clean


# HOOK_FILES_V2 (OpenCode/Claude Code parity): project + user hook JSON files
# Accepted shape: {"hooks": {"before_tool": [{"matcher": "shell|fs_*", "cmd": "python3 hook.py",
# "timeout_s": 5, "on_failure": "block"}]}} or top-level event dict. Claude-style
# PreToolUse/PostToolUse/Stop/AgentStop names are mapped to the gama_hooks event names.
_EVENT_ALIASES = {
    "PreToolUse": "before_tool", "pre_tool": "before_tool", "pre-tool": "before_tool", "pretool": "before_tool",
    "PostToolUse": "after_tool", "post_tool": "after_tool", "post-tool": "after_tool", "posttool": "after_tool",
    "PostToolUseFailure": "PostToolUseFailure", "PermissionRequest": "PermissionRequest",
    "SessionStart": "session_start", "session-start": "session_start", "session_start": "session_start",
    "SessionEnd": "SessionEnd", "session_end": "session_end", "session-end": "session_end",
    "Stop": "Stop", "AgentStop": "AgentStop", "agent_stop": "AgentStop", "agent-stop": "AgentStop",
    "PreCompact": "PreCompact", "PostCompact": "PostCompact", "compact": "compact",
    "SubagentStart": "SubagentStart", "SubagentStop": "SubagentStop",
    "Notification": "Notification", "response_end": "response_end", "error": "error",
    "user_prompt": "user_prompt", "UserPromptSubmit": "user_prompt",
    "user_prompt_submit": "user_prompt", "pre_commit": "pre_commit", "post_commit": "post_commit",
}


def _norm_hook_event(name):
    raw = str(name or "").strip()
    if raw in EVENTS:
        return raw
    if raw in _EVENT_ALIASES:
        return _EVENT_ALIASES[raw]
    low = raw.lower()
    for ev in EVENTS:
        if ev.lower() == low or ev.lower().replace("_", "") == low.replace("_", "").replace("-", ""):
            return ev
    return ""


def _custom_hook_paths():
    """Project (.gama, .claude) > user (~/.gamacode, ~/.claude) hook JSON files."""
    out = []
    seen = set()

    def _add(path, source):
        try:
            p = os.path.realpath(os.path.expanduser(str(path or "")))
        except Exception:
            return
        if not p or p in seen or not os.path.isfile(p):
            return
        try:
            if os.path.getsize(p) > 512 * 1024:
                return
        except Exception:
            return
        seen.add(p)
        out.append((p, source))

    try:
        cwd = os.getcwd()
    except Exception:
        cwd = ""
    if cwd:
        _add(os.path.join(cwd, ".gama", "hooks.json"), "project")
        _add(os.path.join(cwd, ".claude", "hooks.json"), "project")
        _proj_ext = str(os.environ.get("GAMA_HOOKS_PROJECT_CONFIGS") or "").strip().lower() in ("1", "true", "yes", "on")
        if _proj_ext:
            _add(os.path.join(cwd, ".claude", "settings.json"), "project")
            _add(os.path.join(cwd, ".claude", "settings.local.json"), "project")
            _add(os.path.join(cwd, ".codex", "hooks.json"), "project")
    claude_cfg = os.path.expanduser(str(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude"))
    codex_cfg = os.path.expanduser(str(os.environ.get("CODEX_HOME") or "~/.codex"))
    _add(os.path.expanduser("~/.gamacode/hooks.json"), "user")
    _add(os.path.expanduser("~/.claude/hooks.json"), "user")
    _add(os.path.join(claude_cfg, "settings.json"), "user")
    _add(os.path.join(claude_cfg, "settings.local.json"), "user")
    _add(os.path.join(codex_cfg, "hooks.json"), "user")
    for p in str(os.environ.get("GAMA_HOOKS_FILES") or "").split(os.pathsep):
        if p.strip():
            _add(p.strip(), "env")
    return out


def _expand_hook_items(items, inherited_matcher="", _depth=0):
    """Flatten Claude/Codex nested hook groups ({matcher, hooks:[...]}) into leaf items."""
    out = []
    if _depth > 8:
        return out
    for it in items or []:
        if not isinstance(it, dict):
            continue
        matcher = str(it.get("matcher") or inherited_matcher or "").strip()
        nested = it.get("hooks")
        has_cmd = it.get("command") is not None or it.get("cmd") is not None
        if isinstance(nested, list) and not has_cmd and str(it.get("type") or "").strip().lower() in ("", "group", "hooks"):
            out.extend(_expand_hook_items(nested, matcher, _depth + 1))
            continue
        copy = dict(it)
        if matcher and not copy.get("matcher"):
            copy["matcher"] = matcher
        out.append(copy)
    return out


def _load_custom_hooks(path, source):
    """Load one project/user hooks.json/settings.json -> list of hook dicts (fail-open, never raise)."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return []
    if not isinstance(data, dict):
        return []
    h = data.get("hooks") if isinstance(data.get("hooks"), dict) else data
    if not isinstance(h, dict):
        return []
    base_dir = os.path.dirname(os.path.abspath(path))
    stem = os.path.splitext(os.path.basename(path))[0] or "hooks"
    out = []
    for raw_ev, items in h.items():
        ev = _norm_hook_event(raw_ev)
        if not ev or not isinstance(items, list):
            continue
        _seen_items = set()
        for it in _expand_hook_items(items):
            typ = str(it.get("type") or "command").strip().lower()
            if typ not in ("", "command"):
                continue  # prompt/agent/http hook types are not executed in this bus (command-only)
            cmd = it.get("command") if it.get("command") is not None else it.get("cmd")
            args_field = it.get("args")
            if isinstance(args_field, (list, tuple)) and cmd is not None:
                if isinstance(cmd, str):
                    try:
                        base = [cmd] if (os.path.isabs(cmd) and os.path.exists(cmd)) or " " not in cmd else shlex.split(cmd)
                    except Exception:
                        base = []
                    cmd = base + [str(a) for a in args_field]
                elif isinstance(cmd, (list, tuple)):
                    cmd = list(cmd) + [str(a) for a in args_field]
            if not _validate_hook_cmd(cmd, base_dir, allow_abs=True):
                continue
            of = it.get("on_failure")
            if of is None:
                of = it.get("onFailure")
            if isinstance(of, str):
                of = of.strip().lower()
                if of not in ("block", "warn", "ignore", ""):
                    of = ""
            else:
                of = ""
            try:
                to = _clamp_timeout(it.get("timeout_s") or it.get("timeout") or 0) if (it.get("timeout_s") or it.get("timeout")) else None
            except Exception:
                to = None
            _sig = (ev, repr(cmd), str(it.get("matcher") or "").strip(), of, to)
            if _sig in _seen_items:
                continue
            _seen_items.add(_sig)
            out.append({"event": ev, "cmd": cmd, "on_failure": of,
                        "matcher": str(it.get("matcher") or "").strip(),
                        "timeout_s": to, "dir": base_dir,
                        "plugin": "custom:%s:%s" % (stem, source), "source": source})
    return out


_EVENT_TO_CLAUDE = {
    "before_tool": "PreToolUse",
    "after_tool": "PostToolUse",
    "PostToolUseFailure": "PostToolUseFailure",
    "PermissionRequest": "PermissionRequest",
    "session_start": "SessionStart",
    "user_prompt": "UserPromptSubmit",
    "SessionEnd": "SessionEnd",
    "Stop": "Stop",
    "AgentStop": "AgentStop",
    "PreCompact": "PreCompact",
    "PostCompact": "PostCompact",
    "Notification": "Notification",
    "SubagentStart": "SubagentStart",
    "SubagentStop": "SubagentStop",
}

_TOOL_TO_CLAUDE = {
    "shell": "Bash", "run": "Bash", "bash": "Bash", "exec": "Bash",
    "gamashell": "Bash", "sandbox_shell": "Bash", "terminal": "Bash",
    "fs_read": "Read", "read": "Read", "file_get": "Read",
    "fs_list": "List",
    "glob": "Glob",
    "grep": "Grep",
    "fs_edit": "Edit", "edit": "Edit", "apply_patch": "Edit", "multi_file_edit": "Edit",
    "fs_write": "Write", "write": "Write", "file_put": "Write", "write_file": "Write",
    "web": "WebFetch", "web_fetch": "WebFetch", "webfetch": "WebFetch",
    "web_search": "WebSearch",
}


def claude_event_name(event, payload=None):
    """Map gama event name -> Claude Code hook_event_name (stdlib, never raises)."""
    try:
        ev = str(event or "").strip()
        mapped = _EVENT_TO_CLAUDE.get(ev)
        if mapped:
            return mapped
        if isinstance(payload, dict):
            pe = payload.get("event")
            if isinstance(pe, str) and pe.strip():
                return _EVENT_TO_CLAUDE.get(pe.strip(), pe.strip())
        return ev
    except Exception:
        return str(event or "")


def claude_tool_name(tool):
    """Map gama tool name -> Claude Code tool_name (stdlib, never raises)."""
    try:
        t = str(tool or "").strip()
        if not t:
            return ""
        return _TOOL_TO_CLAUDE.get(t, _TOOL_TO_CLAUDE.get(t.lower(), t))
    except Exception:
        return str(tool or "")


def _claude_tool_input(tool, raw_tool, args):
    """Build Claude tool_input dict from gama args (string JSON/dict/repl), never raises."""
    ti = {}
    try:
        if isinstance(args, dict):
            ti = dict(args)
        elif isinstance(args, str) and args.strip():
            parsed = None
            try:
                parsed = json.loads(args)
            except Exception:
                parsed = None
            if isinstance(parsed, dict):
                ti = dict(parsed)
            elif parsed is not None and isinstance(parsed, str):
                ti = {"command": parsed} if tool == "Bash" or raw_tool in ("shell", "run", "bash", "exec") else {"input": parsed}
            elif parsed is not None:
                ti = ({"command": str(parsed)}
                      if tool == "Bash" or raw_tool in ("shell", "run", "bash", "exec")
                      else {"input": parsed})
            elif args.lstrip().startswith(("{", "[")):
                # Truncated JSON blob (e.g. long shell command cut at 2000 chars):
                # recover cmd/command string if present so external Bash hooks still work.
                ti = {}
                if tool == "Bash" or raw_tool in ("shell", "run", "bash", "exec"):
                    m = re.search(r'"(?:cmd|command)"\s*:\s*"((?:[^"\\]|\\.)*)', args)
                    if m:
                        raw_cmd = m.group(1)
                        try:
                            raw_cmd = json.loads('"' + raw_cmd + '"')
                        except Exception:
                            pass
                        if raw_cmd:
                            ti = {"command": raw_cmd}
            else:
                ti = {"command": args} if tool == "Bash" or raw_tool in ("shell", "run", "bash", "exec") else {"input": args}
        elif args is not None:
            ti = {"command": str(args)} if tool == "Bash" else {"input": str(args)}
    except Exception:
        ti = {}
    try:
        if tool == "Bash":
            if "command" not in ti and "cmd" in ti:
                ti["command"] = ti.get("cmd")
            if "command" not in ti and raw_tool:
                # keep raw key as command only if it looks like a shell call without args
                pass
        if tool in ("Read", "Edit", "Write"):
            if "file_path" not in ti:
                for k in ("path", "file", "filename"):
                    v = ti.get(k)
                    if isinstance(v, str) and v:
                        ti["file_path"] = v
                        break
    except Exception:
        pass
    return ti


def _hook_is_plugin(hook):
    try:
        return isinstance(hook, dict) and hook.get("source") == "plugin"
    except Exception:
        return False


def _hook_payload_for(hook, event, payload):
    """Return stdin payload dict for one hook.

    Plugin hooks keep exact gama payload (no new keys). Custom user/project/env
    hooks get Claude Code schema fields added alongside original gama keys.
    """
    base = payload if isinstance(payload, dict) else {}
    out = dict(base)
    if _hook_is_plugin(hook):
        return out
    try:
        p = base
        raw_tool = p.get("tool")
        if not raw_tool:
            raw_tool = p.get("name") or p.get("tool_name") or ""
        raw_tool_s = str(raw_tool or "").strip()
        ctool = claude_tool_name(raw_tool_s)
        if "event" not in out or not out.get("event"):
            out["event"] = event
        if "hook_event_name" not in out or not out.get("hook_event_name"):
            out["hook_event_name"] = claude_event_name(event, p)
        if "tool_name" not in out or not out.get("tool_name"):
            out["tool_name"] = ctool
        if "tool_input" not in out or not isinstance(out.get("tool_input"), dict):
            if isinstance(out.get("tool_input"), str):
                try:
                    parsed = json.loads(out.get("tool_input"))
                except Exception:
                    parsed = None
                if isinstance(parsed, dict):
                    out["tool_input"] = parsed
                else:
                    out["tool_input"] = _claude_tool_input(ctool, raw_tool_s, p.get("args"))
            else:
                out["tool_input"] = _claude_tool_input(ctool, raw_tool_s, p.get("args"))
        if "session_id" not in out or out.get("session_id") in (None, ""):
            sid = p.get("sid") if p.get("sid") not in (None, "") else p.get("session_id")
            out["session_id"] = str(sid) if sid is not None else ""
        if "cwd" not in out or not out.get("cwd"):
            cwd = p.get("cwd")
            if not isinstance(cwd, str) or not cwd:
                try:
                    cwd = os.getcwd()
                except Exception:
                    cwd = ""
            out["cwd"] = cwd
    except Exception:
        pass
    return out


def _hook_stdin(hook, event, payload, base_stdin):
    """Compute stdin JSON string for one hook; plugin hooks use base_stdin exactly."""
    try:
        if _hook_is_plugin(hook) or not isinstance(payload, dict):
            return base_stdin
        data = _hook_payload_for(hook, event, payload)
        return json.dumps(data, ensure_ascii=False, default=str)
    except Exception:
        return base_stdin


def _hook_matcher_ok(matcher, payload, claude_tool=None):
    m = str(matcher or "").strip()
    if not m or m in ("*", ".*"):
        return True
    p = payload if isinstance(payload, dict) else {}
    tool = str(p.get("tool") or p.get("name") or "")
    if not tool:
        return True  # matcher only filters tool events; non-tool events pass
    ct = str(claude_tool or "").strip()
    candidates = [tool]
    if ct and ct not in candidates:
        candidates.append(ct)
    for cand in candidates:
        try:
            if re.search(m, cand, re.I):
                return True
        except Exception:
            pass
        try:
            import fnmatch as _fn
            if _fn.fnmatchcase(cand.lower(), m.lower()):
                return True
        except Exception:
            pass
    return False



def load_hooks(plugins_root=None):
    """{event: [{"plugin", "cmd", "dir", ...}, ...]} iz plugin.json + project/user hook JSON."""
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
                 "on_failure": hook.get("on_failure") or "",
                 "matcher": hook.get("matcher") or "",
                 "timeout_s": hook.get("timeout_s"), "source": "plugin"}
            )
            total += 1
            if total >= MAX_HOOKS:
                return result
    # HOOK_FILES_V2: custom project/user hooks (only when using default plugins root,
    # so explicit plugins_root=tmp_path in tests/tools stays isolated).
    if plugins_root is None:
        for _path, _src in _custom_hook_paths():
            for _h in _load_custom_hooks(_path, _src):
                _ev = _h.get("event")
                if _ev not in result:
                    continue
                result[_ev].append(_h)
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
    if hook.get("timeout_s"):
        timeout = _clamp_timeout(hook.get("timeout_s"))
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
        if event in ("before_tool", "after_tool", "PermissionRequest", "PostToolUseFailure"):
            _base_p = payload if isinstance(payload, dict) else {}
            _raw_tool = str(_base_p.get("tool") or _base_p.get("name") or "")
            _ct_m = (None if _hook_is_plugin(hook) or not _raw_tool
                     else claude_tool_name(_raw_tool))
            if not _hook_matcher_ok(hook.get("matcher"), _base_p, claude_tool=_ct_m):
                continue
        hook["dir"] = hook.get("dir") or plugins_root or PLUGINS_ROOT
        try:
            _hook_stdin_data = _hook_stdin(hook, event, _payload, stdin_data)
        except Exception:
            _hook_stdin_data = stdin_data
        entry, errs, effects, executed = _run_hook(
            hook, event, _hook_stdin_data, timeout, env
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
