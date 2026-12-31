#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only compatibility loader for MCP server configs from other agents.

Supports:
  * Claude Code: ~/.claude.json -> mcpServers
  * Codex CLI:   $CODEX_HOME/config.toml or ~/.codex/config.toml -> [mcp_servers]
  * OpenCode:    ~/.config/opencode/opencode.json(c) or opencode.json -> mcp

The loader never writes configs and never prints env values. Runtime merging is
opt-in via GAMA_MCP_ECOSYSTEM=1 or non-public profiles (full/code/general/business).
Only commands whose executable is in SAFE_RUNTIME_BINS are merged into the live
MCP manager by default; use GAMA_MCP_COMPAT_ALLOW_ANY=1 to lift that filter.
"""
from __future__ import annotations

import json
import os
import re
import shlex

try:  # Python 3.11+
    import tomllib as _tomllib
except Exception:  # pragma: no cover
    _tomllib = None

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
SAFE_RUNTIME_BINS = {"npx", "python3", "python", "node", "uvx", "uv", "bun", "deno"}


def _home():
    return os.path.expanduser("~")


def _codex_home():
    return os.path.expanduser(str(os.environ.get("CODEX_HOME") or os.path.join(_home(), ".codex")))


def _opencode_config_candidates(project=None):
    cands = []
    base = os.path.expanduser(str(os.environ.get("GAMA_OPENCODE_CONFIG") or os.path.join(_home(), ".config", "opencode")))
    for n in ("opencode.jsonc", "opencode.json"):
        cands.append(os.path.join(base, n))
    if project:
        for n in ("opencode.jsonc", "opencode.json", os.path.join(".opencode", "opencode.jsonc"), os.path.join(".opencode", "opencode.json")):
            cands.append(os.path.join(project, n))
    return cands


def _loads_jsonc(text):
    try:
        return json.loads(text)
    except Exception:
        pass
    try:
        from gama_strip_jsonc import strip_jsonc
        stripped = strip_jsonc(None, text)
    except Exception:
        return None
    # also tolerate JSONC trailing commas before } or ] (outside strings)
    out, in_str, esc, i, n = [], False, False, 0, len(stripped)
    while i < n:
        ch = stripped[i]
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue
        if ch == ",":
            j = i + 1
            while j < n and stripped[j] in " \t\r\n":
                j += 1
            if j < n and stripped[j] in "}]":
                i += 1
                continue
        out.append(ch)
        i += 1
    try:
        return json.loads("".join(out))
    except Exception:
        return None


def _bool_enabled(raw):
    v = raw.get("enabled", True) if isinstance(raw, dict) else True
    if isinstance(v, str):
        return v.strip().lower() not in ("0", "false", "off", "no", "")
    return bool(v)


def _norm_entry(name, raw, source):
    if not isinstance(name, str) or not NAME_RE.match(name):
        return None
    if not isinstance(raw, dict):
        return None
    enabled = _bool_enabled(raw)
    entry = {"enabled": enabled, "source": source}
    cmd = raw.get("command")
    args = raw.get("args")
    if cmd is not None:
        tokens = []
        if isinstance(cmd, (list, tuple)):
            tokens = [str(x) for x in cmd if x is not None]
            if isinstance(args, (list, tuple)):
                tokens.extend(str(x) for x in args)
        elif isinstance(cmd, str) and cmd.strip():
            try:
                tokens = shlex.split(cmd)
            except Exception:
                tokens = cmd.split()
            if isinstance(args, (list, tuple)):
                tokens.extend(str(x) for x in args)
        if not tokens:
            return None
        env = raw.get("environment") if isinstance(raw.get("environment"), dict) else raw.get("env")
        env = {str(k): str(v) for k, v in env.items() if str(k)} if isinstance(env, dict) else {}
        entry.update({"type": "local", "command": tokens, "environment": env})
        return entry
    url = raw.get("url")
    if isinstance(url, str) and url.strip():
        headers = raw.get("headers") if isinstance(raw.get("headers"), dict) else {}
        typ = str(raw.get("type") or "remote").strip().lower()
        if typ in ("streamable-http", "streamable_http", "http", "https", "sse", "remote"):
            entry.update({"type": typ if typ != "remote" else "remote", "url": url.strip(),
                          "headers": {str(k): str(v) for k, v in headers.items()}})
            return entry
    return None


def load_codex(path=None):
    """Return {name: entry} from Codex config.toml [mcp_servers]."""
    p = path or os.path.join(_codex_home(), "config.toml")
    try:
        if not os.path.isfile(p):
            return {}
        raw = open(p, "rb").read(2 * 1024 * 1024)
        data = _tomllib.loads(raw.decode("utf-8")) if _tomllib is not None else {}
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    servers = data.get("mcp_servers") if isinstance(data.get("mcp_servers"), dict) else data.get("mcpServers")
    if not isinstance(servers, dict):
        return {}
    out = {}
    for name, ent in servers.items():
        n = _norm_entry(str(name), ent, "codex")
        if n:
            out[str(name)] = n
    return out


def load_claude(path=None, project=None):
    """Return {name: entry} from Claude ~/.claude.json mcpServers (and project local map if project given)."""
    p = path or os.path.expanduser(os.path.join(_home(), ".claude.json"))
    try:
        if not os.path.isfile(p):
            return {}
        data = json.loads(open(p, encoding="utf-8").read(4 * 1024 * 1024))
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    servers = {}
    if isinstance(data.get("mcpServers"), dict):
        for name, ent in data["mcpServers"].items():
            n = _norm_entry(str(name), ent, "claude")
            if n:
                servers[str(name)] = n
    projs = data.get("projects")
    if project and isinstance(projs, dict):
        pm = projs.get(os.path.abspath(project)) or projs.get(project)
        if isinstance(pm, dict) and isinstance(pm.get("mcpServers"), dict):
            for name, ent in pm["mcpServers"].items():
                n = _norm_entry(str(name), ent, "claude-project")
                if n:
                    servers[str(name)] = n  # project local overrides global
    return servers


def load_opencode(path=None, project=None):
    """Return {name: entry} from OpenCode opencode.json(c) mcp block."""
    paths = [path] if path else _opencode_config_candidates(project)
    out = {}
    for p in paths:
        try:
            if not p or not os.path.isfile(p):
                continue
            data = _loads_jsonc(open(p, encoding="utf-8").read(2 * 1024 * 1024))
            if not isinstance(data, dict):
                continue
            raw = data.get("mcp") if isinstance(data.get("mcp"), dict) else data.get("mcpServers")
            if not isinstance(raw, dict):
                continue
            for name, ent in raw.items():
                # OpenCode uses {type: "local"|"remote", command: [...], environment, url, headers}
                n = _norm_entry(str(name), ent, "opencode")
                if n:
                    out[str(name)] = n
        except Exception:
            continue
    return out


def ecosystem_enabled():
    """Opt-in: set GAMA_MCP_ECOSYSTEM=1 to merge Claude/Codex/OpenCode MCP configs."""
    v = os.environ.get("GAMA_MCP_ECOSYSTEM")
    if v is None or str(v).strip() == "":
        return False
    return str(v).strip().lower() in ("1", "true", "yes", "on")


def safe_runtime_entry(entry, name="compat"):
    if not isinstance(entry, dict):
        return False
    if not _bool_enabled(entry):
        return False
    if not entry.get("url") and (not isinstance(entry.get("command"), (list, tuple)) or not entry.get("command")):
        return False
    try:
        from gama_mcp_native import _validate_entry
        _validate_entry(str(name or "compat"), entry)
        return True
    except Exception:
        return False


def discover(cwd=None, project=None):
    """Merge Claude/Codex/OpenCode servers (precedence: claude > codex > opencode)."""
    proj = project if project is not None else cwd
    out = {}
    for loader in (lambda: load_opencode(project=proj), load_codex, lambda: load_claude(project=proj)):
        try:
            for name, ent in loader().items():
                out[name] = dict(ent)
        except Exception:
            continue
    return out


def runtime_entries(cwd=None, project=None):
    """Discovered entries filtered for safe runtime inclusion; native registry wins via caller."""
    out = {}
    for name, ent in discover(cwd=cwd, project=project).items():
        if safe_runtime_entry(ent, name=name):
            out[name] = ent
    return out
