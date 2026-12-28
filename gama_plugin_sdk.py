#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GAMA plugin SDK (stdlib only): manifest validation, inspection and safe local registry ops.

This module only reads/parses JSON metadata and copies files. It NEVER imports or
executes plugin code.

Layout matches the live GAMA loader (gama_harness.py PLUGIN_LOADER_V1):
    <root>/<name>/plugin.json  ->  tool plugin__<name>__<tool>
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import stat
import tempfile

API_VERSION = "1"
DEFAULT_PLUGINS_ROOT = "~/.gamacode/plugins"
MANIFEST_FILENAME = "plugin.json"

# Size / count limits (validation and install).
MAX_MANIFEST_BYTES = 256 * 1024
MAX_TOOLS = 64
MAX_HOOKS = 64
MAX_DESCRIPTION_CHARS = 4000
MAX_TOOL_DESCRIPTION_CHARS = 2000
MAX_HOOK_DESCRIPTION_CHARS = 1000
MAX_SCHEMA_BYTES = 64 * 1024
MAX_COMMAND_ARGS = 32
MAX_COMMAND_ARG_CHARS = 512
MAX_FS_ROOTS = 32
MAX_FS_ROOT_CHARS = 1024
MAX_PATH_CHARS = 4096
MAX_SCAN_ENTRIES = 1000
MAX_INSTALL_FILES = 1000
MAX_INSTALL_BYTES = 64 * 1024 * 1024
MAX_INSTALL_FILE_BYTES = 16 * 1024 * 1024

PLUGIN_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
TOOL_NAME_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}$")
VERSION_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z._+-]{0,63}$")
_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_SCRIPT_EXT_RE = re.compile(r"\.(?:py|sh|bash|js|mjs|cjs|ts|rb|pl|exe|bat|cmd|ps1)$", re.I)

SIDE_EFFECTS = ("none", "read", "write", "send", "destructive")
LEGACY_HOOK_EVENTS = ("before_tool", "after_tool", "on_start")

# Hook events accepted by gama_hooks.py (live plugin.json hook loader).
HOOK_EVENTS = (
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


class PluginError(ValueError):
    """Safe, user-facing SDK error (no tracebacks, bounded message)."""


def _q(value, limit=60):
    """Short printable representation for error messages."""
    text = repr(value)
    if len(text) > limit:
        text = text[:limit] + "…"
    return text


def is_safe_plugin_id(value):
    """True for a plugin id that is safe as a directory name and matches the loader."""
    if not isinstance(value, str) or not value or value != value.strip():
        return False
    if ".." in value or "/" in value or "\\" in value:
        return False
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        return False
    return bool(PLUGIN_NAME_RE.match(value))


def is_safe_tool_name(value):
    if not isinstance(value, str) or not value or value != value.strip():
        return False
    if ".." in value or "/" in value or "\\" in value:
        return False
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        return False
    return bool(TOOL_NAME_RE.match(value))


def is_safe_rel_path(value):
    """True for a non-empty relative path with no absolute/drive/UNC/traversal parts."""
    if not isinstance(value, str) or not value or value != value.strip():
        return False
    if len(value) > MAX_COMMAND_ARG_CHARS:
        return False
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        return False
    if value.startswith(("/", "\\")) or os.path.isabs(value) or _DRIVE_RE.match(value):
        return False
    parts = re.split(r"[\\/]+", value)
    return ".." not in parts


def _has_bad_chars(value):
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in value)


def _looks_like_path(token):
    return "/" in token or "\\" in token or token in (".", "..") or bool(_SCRIPT_EXT_RE.search(token))


def _command_token_error(token):
    if not isinstance(token, str) or not token.strip():
        return "must be a non-empty string"
    if len(token) > MAX_COMMAND_ARG_CHARS:
        return "longer than %d chars" % MAX_COMMAND_ARG_CHARS
    if _has_bad_chars(token):
        return "contains control characters"
    if _looks_like_path(token) and not is_safe_rel_path(token.strip()):
        return "unsafe path (absolute, drive, traversal or oversized)"
    return ""


def _validate_command(command, prefix):
    errors = []
    if not isinstance(command, list) or not command:
        return ["%s must be a non-empty list of strings" % prefix]
    if len(command) > MAX_COMMAND_ARGS:
        errors.append("%s has too many args (max %d)" % (prefix, MAX_COMMAND_ARGS))
    for j, token in enumerate(command):
        err = _command_token_error(token)
        if err:
            errors.append("%s[%d] %s" % (prefix, j, err))
    return errors


def _validate_description(value, prefix, max_chars, required=True):
    if value is None:
        return ["missing %s" % prefix] if required else []
    if not isinstance(value, str):
        return ["%s must be a string" % prefix]
    if not value.strip():
        return ["%s is empty" % prefix]
    if len(value) > max_chars:
        return ["%s too long (max %d chars)" % (prefix, max_chars)]
    if "\x00" in value:
        return ["%s contains NUL" % prefix]
    return []


def _manifest_size_error(data):
    try:
        raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError, RecursionError):
        return ["manifest is not JSON-serializable"]
    if len(raw) > MAX_MANIFEST_BYTES:
        return ["manifest exceeds %d bytes" % MAX_MANIFEST_BYTES]
    return []


def is_legacy_hook_manifest(data):
    """True for the legacy {name, version, hooks} shape (no apiVersion and no tools)."""
    return (isinstance(data, dict) and "apiVersion" not in data and "tools" not in data
            and isinstance(data.get("hooks"), list))


def validate_manifest(data, dirname=None, allow_hook_only=False):
    """Validate a manifest dict. Returns list of error strings ([] == valid).

    dirname: when given (plugin folder name), the manifest 'name' must match it
    (same rule as gama_harness._plugin_validate).
    allow_hook_only: accept canonical hook-only plugins (empty tools) for legacy migration.
    """
    if not isinstance(data, dict):
        return ["manifest must be a JSON object"]

    errors = _manifest_size_error(data)

    # --- name / optional id alias ---
    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        errors.append("missing or empty 'name'")
    elif not is_safe_plugin_id(name):
        errors.append("invalid 'name' %s" % _q(name))
    elif dirname is not None and name != dirname:
        errors.append("'name' %s does not match folder %s" % (_q(name), _q(dirname)))
    if "id" in data and data.get("id") is not None:
        pid = data.get("id")
        if not isinstance(pid, str) or pid != name:
            errors.append("'id' must be a string equal to 'name'")

    # --- apiVersion ---
    if data.get("apiVersion") != API_VERSION:
        errors.append("apiVersion must be string %s (found %s)" % (_q(API_VERSION), _q(data.get("apiVersion"))))

    # --- version ---
    ver = data.get("version")
    if not isinstance(ver, str) or not ver.strip():
        errors.append("missing or empty 'version'")
    elif not VERSION_RE.match(ver):
        errors.append("invalid 'version' %s" % _q(ver))

    # --- description ---
    errors.extend(_validate_description(data.get("description"), "'description'", MAX_DESCRIPTION_CHARS))

    # --- hotReload (optional canonical boolean) ---
    if "hotReload" in data and not isinstance(data.get("hotReload"), bool):
        errors.append("'hotReload' must be a boolean")

    # --- tools ---
    tools = data.get("tools")
    if allow_hook_only and (tools is None or tools == []):
        tools = []
    elif not isinstance(tools, list) or not tools:
        errors.append("'tools' must be a non-empty list")
        tools = []
    elif len(tools) > MAX_TOOLS:
        errors.append("'tools' has too many entries (max %d)" % MAX_TOOLS)
        tools = tools[:MAX_TOOLS]
    seen = set()
    for i, tool in enumerate(tools):
        p = "tools[%d]" % i
        if not isinstance(tool, dict):
            errors.append("%s must be an object" % p)
            continue
        tn = tool.get("name")
        if not is_safe_tool_name(tn):
            errors.append("%s.name invalid %s" % (p, _q(tn)))
        elif tn in seen:
            errors.append("%s.name duplicate %s" % (p, _q(tn)))
        else:
            seen.add(tn)
        errors.extend(_validate_description(tool.get("description"), p + ".description",
                                            MAX_TOOL_DESCRIPTION_CHARS))
        schema = tool.get("parameters", tool.get("schema"))
        if not isinstance(schema, dict) or schema.get("type") != "object":
            errors.append("%s.parameters must be a JSON schema object with type=object" % p)
        else:
            try:
                raw_schema = json.dumps(schema, ensure_ascii=False).encode("utf-8")
            except (TypeError, ValueError, RecursionError):
                errors.append("%s.parameters is not JSON-serializable" % p)
            else:
                if len(raw_schema) > MAX_SCHEMA_BYTES:
                    errors.append("%s.parameters exceeds %d bytes" % (p, MAX_SCHEMA_BYTES))
        errors.extend(_validate_command(tool.get("command"), p + ".command"))

        raw_se = tool.get("side_effect", "none")
        if raw_se is None:
            raw_se = "none"
        if not isinstance(raw_se, str):
            errors.append("%s.side_effect must be a string" % p)
        elif raw_se.strip().lower() not in SIDE_EFFECTS:
            errors.append("%s.side_effect invalid %s" % (p, _q(raw_se)))

        to = tool.get("timeout_s", 20)
        if isinstance(to, bool) or not isinstance(to, (int, float)):
            errors.append("%s.timeout_s must be a number > 0" % p)
        else:
            try:
                _tof = float(to)
            except (OverflowError, ValueError, TypeError):
                _tof = float("nan")
            if not math.isfinite(_tof) or _tof <= 0 or _tof > 3600:
                errors.append("%s.timeout_s must be a finite number in (0, 3600]" % p)

    # --- hooks (optional; gama_hooks schema) ---
    if "hooks" in data:
        hooks = data.get("hooks")
        if not isinstance(hooks, list):
            errors.append("'hooks' must be a list")
            hooks = []
        elif len(hooks) > MAX_HOOKS:
            errors.append("'hooks' has too many entries (max %d)" % MAX_HOOKS)
            hooks = hooks[:MAX_HOOKS]
        for i, hook in enumerate(hooks):
            p = "hooks[%d]" % i
            if not isinstance(hook, dict):
                errors.append("%s must be an object" % p)
                continue
            event = hook.get("event")
            if not isinstance(event, str) or event not in HOOK_EVENTS:
                errors.append("%s.event invalid %s" % (p, _q(event)))
            cmd = hook.get("cmd")
            if isinstance(cmd, str):
                if not is_safe_rel_path(cmd):
                    errors.append("%s.cmd must be a safe relative path" % p)
            elif isinstance(cmd, list):
                errors.extend(_validate_command(cmd, p + ".cmd"))
            else:
                errors.append("%s.cmd must be a safe relative path or argv list" % p)
            if "description" in hook and hook.get("description") is not None:
                errors.extend(_validate_description(hook.get("description"), p + ".description",
                                                    MAX_HOOK_DESCRIPTION_CHARS))
            _of = hook.get("on_failure")
            if _of is None:
                _of = hook.get("onFailure")
            if _of is not None and (not isinstance(_of, str) or _of.strip().lower() not in ("", "block", "warn", "ignore")):
                errors.append("%s.on_failure must be one of: block, warn, ignore" % p)

    # --- permissions (optional) ---
    perms = data.get("permissions")
    if perms is not None:
        if not isinstance(perms, dict):
            errors.append("'permissions' must be an object")
        else:
            for key in ("net", "self_sandbox"):
                if key in perms and not isinstance(perms.get(key), bool):
                    errors.append("permissions.%s must be a boolean" % key)
            if "fs_roots" in perms:
                roots = perms.get("fs_roots")
                if not isinstance(roots, list):
                    errors.append("permissions.fs_roots must be a list")
                else:
                    if len(roots) > MAX_FS_ROOTS:
                        errors.append("permissions.fs_roots has too many entries (max %d)" % MAX_FS_ROOTS)
                    for i, root in enumerate(roots[:MAX_FS_ROOTS]):
                        rp = "permissions.fs_roots[%d]" % i
                        if not isinstance(root, str) or not root or len(root) > MAX_FS_ROOT_CHARS:
                            errors.append("%s must be a non-empty string <= %d chars" % (rp, MAX_FS_ROOT_CHARS))
                        elif _has_bad_chars(root) or not os.path.isabs(root):
                            errors.append("%s must be an absolute path without control characters" % rp)
                        elif ".." in re.split(r"[\\/]+", root):
                            errors.append("%s must not contain '..'" % rp)

    return errors


def canonical_manifest(data, dirname=None):
    """Unify canonical SDK manifests and legacy {name,version,hooks} manifests.

    Returns (canonical_dict, errors, warnings). Legacy hook-only manifests are
    normalized (apiVersion='1', description default, tools=[]) and marked schema='legacy-hooks';
    canonical manifests keep tools/hooks/permissions/hotReload. Never executes code.
    """
    if not isinstance(data, dict):
        return {}, ["manifest must be a JSON object"], []
    legacy = is_legacy_hook_manifest(data)
    mf = dict(data)
    warnings = []
    if legacy:
        mf.setdefault("apiVersion", API_VERSION)
        if not isinstance(mf.get("description"), str) or not str(mf.get("description")).strip():
            mf["description"] = "Legacy hook plugin %s" % (str(mf.get("name") or "plugin"))[:200]
        mf["tools"] = []
        mf.setdefault("permissions", {})
        mf.setdefault("hotReload", False)
        warnings.append("legacy hook-only manifest normalized; add canonical tools[] to load tools")
    errors = validate_manifest(mf, dirname=dirname, allow_hook_only=bool(legacy))
    canon = dict(mf)
    canon["schema"] = "legacy-hooks" if legacy else "canonical"
    canon["legacy"] = bool(legacy)
    return canon, errors, warnings


def _resolve_manifest_path(path):
    if not isinstance(path, (str, os.PathLike)):
        raise PluginError("manifest path must be a string")
    raw = os.fspath(path)
    if not isinstance(raw, str) or not raw.strip():
        raise PluginError("manifest path is empty")
    if len(raw) > MAX_PATH_CHARS:
        raise PluginError("manifest path too long")
    if "\x00" in raw:
        raise PluginError("manifest path contains NUL")
    try:
        if os.path.islink(raw):
            raise PluginError("symlink not allowed: %s" % raw[-120:])
        if not os.path.exists(raw):
            raise PluginError("not found: %s" % raw[-120:])
        if os.path.isdir(raw):
            return os.path.join(raw, MANIFEST_FILENAME)
        return raw
    except OSError as exc:
        raise PluginError("cannot access %s: %s" % (raw[-120:], exc.strerror or "OS error")) from None


def load_manifest(path):
    """Load and parse plugin.json (or a plugin dir) safely.

    Checks symlink/regular-file/size limits and rejects non-finite JSON constants.
    Does NOT validate the schema; use validate_manifest()/check_plugin() for that.
    Raises PluginError on any read/parse/safety problem.
    """
    manifest_path = _resolve_manifest_path(path)
    try:
        st = os.lstat(manifest_path)
    except OSError:
        raise PluginError("manifest not found: %s" % manifest_path[-120:]) from None
    if stat.S_ISLNK(st.st_mode):
        raise PluginError("symlink manifest not allowed")
    if not stat.S_ISREG(st.st_mode):
        raise PluginError("manifest is not a regular file")
    if st.st_size > MAX_MANIFEST_BYTES:
        raise PluginError("manifest exceeds %d bytes" % MAX_MANIFEST_BYTES)
    try:
        with open(manifest_path, "rb") as fh:
            raw = fh.read(MAX_MANIFEST_BYTES + 1)
    except OSError as exc:
        raise PluginError("cannot read manifest: %s" % (exc.strerror or "OS error")) from None
    if len(raw) > MAX_MANIFEST_BYTES:
        raise PluginError("manifest exceeds %d bytes" % MAX_MANIFEST_BYTES)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise PluginError("manifest is not valid UTF-8") from None
    try:
        data = json.loads(text, parse_constant=_reject_json_constant)
    except (ValueError, RecursionError) as exc:
        raise PluginError("invalid JSON: %s" % str(exc)[:160]) from None
    if not isinstance(data, dict):
        raise PluginError("manifest must be a JSON object")
    return data


def _reject_json_constant(token):
    raise ValueError("non-finite JSON constant %s" % token)


def _empty_report(path=None):
    return {
        "ok": False,
        "valid": False,
        "name": None,
        "id": None,
        "version": None,
        "apiVersion": None,
        "description": None,
        "path": str(path) if path is not None else None,
        "manifest_path": None,
        "tool_count": 0,
        "tools": [],
        "hooks": [],
        "schema": None,
        "legacy": False,
        "permissions": {},
        "hotReload": False,
        "errors": [],
        "warnings": [],
    }


def _summarize_manifest(mf):
    tools = []
    for tool in mf.get("tools") or []:
        se = tool.get("side_effect", "none")
        se = "none" if se is None else str(se).strip().lower()
        tools.append({
            "name": tool.get("name"),
            "description": tool.get("description"),
            "side_effect": se,
            "timeout_s": float(tool.get("timeout_s", 20)),
            "command": list(tool.get("command") or []),
        })
    hooks = []
    for hook in mf.get("hooks") or []:
        hooks.append({
            "event": hook.get("event"),
            "cmd": hook.get("cmd"),
            "description": hook.get("description"),
            "on_failure": str(hook.get("on_failure", hook.get("onFailure")) or "").strip().lower() or None,
        })
    return {
        "name": mf.get("name"),
        "id": mf.get("name"),
        "version": mf.get("version"),
        "apiVersion": mf.get("apiVersion"),
        "description": mf.get("description"),
        "schema": mf.get("schema", "canonical"),
        "legacy": bool(mf.get("legacy", False)),
        "permissions": dict(mf.get("permissions") or {}) if isinstance(mf.get("permissions"), dict) else {},
        "hotReload": bool(mf.get("hotReload", False)),
        "tool_count": len(tools),
        "tools": tools,
        "hooks": hooks,
    }


def check_plugin(path):
    """Validate one plugin directory (or plugin.json file) without executing code.

    Always returns a JSON-serializable report dict with keys ok/valid/errors/...
    """
    report = _empty_report(path)
    try:
        raw = os.fspath(path) if isinstance(path, (str, os.PathLike)) else ""
    except TypeError:
        raw = ""
    if not raw or (isinstance(raw, str) and not raw.strip()):
        report["errors"].append("plugin path is empty")
        return report
    if isinstance(raw, str) and (len(raw) > MAX_PATH_CHARS or "\x00" in raw):
        report["errors"].append("plugin path invalid")
        return report
    report["path"] = raw
    try:
        if os.path.islink(raw):
            report["errors"].append("symlink plugin path not allowed")
            return report
        if not os.path.exists(raw):
            report["errors"].append("plugin path not found")
            return report
        is_dir = os.path.isdir(raw)
        if is_dir:
            dirname = os.path.basename(os.path.abspath(raw))
            manifest_path = os.path.join(raw, MANIFEST_FILENAME)
            if not os.path.lexists(manifest_path):
                report["name"] = dirname
                report["errors"].append("missing %s" % MANIFEST_FILENAME)
                return report
        else:
            manifest_path = raw
            dirname = os.path.basename(os.path.dirname(os.path.abspath(raw)))
        report["name"] = dirname
        report["manifest_path"] = manifest_path
        mf = load_manifest(manifest_path)
        canon, errors, warnings = canonical_manifest(mf, dirname=dirname)
        if warnings:
            report["warnings"] = list(warnings)
        if errors:
            report["errors"] = errors
            return report
        report.update(_summarize_manifest(canon))
        report["warnings"] = list(warnings)
        report["ok"] = True
        report["valid"] = True
    except PluginError as exc:
        report["errors"].append(str(exc))
    except OSError as exc:
        report["errors"].append("cannot inspect plugin: %s" % (exc.strerror or "OS error"))
    return report


def _token_est(chars):
    return max(0, int(math.ceil(max(0, int(chars or 0)) / 4.0)))


def plugin_details(path):
    """Static inventory + rough token cost estimate (no execution).

    Token counts are heuristic (4 chars ≈ 1 token), deterministic, and intended
    for comparing prompt-budget impact of plugins, not exact billing.
    """
    rep = check_plugin(path)
    tools = list(rep.get("tools") or [])
    hooks = list(rep.get("hooks") or [])
    desc = str(rep.get("description") or "")
    desc_tokens = _token_est(len(desc))
    tool_items = []
    tool_tokens = 0
    for t in tools:
        chars = (len(str(t.get("name") or "")) + len(str(t.get("description") or ""))
                 + len(json.dumps(t.get("command") or [], ensure_ascii=False, default=str)))
        tok = _token_est(chars)
        tool_tokens += tok
        tool_items.append({"name": t.get("name"), "side_effect": t.get("side_effect"),
                           "estimated_tokens": tok})
    hook_items = []
    hook_tokens = 0
    for h in hooks:
        chars = (len(str(h.get("event") or "")) + len(str(h.get("description") or ""))
                 + len(json.dumps(h.get("cmd") or [], ensure_ascii=False, default=str)))
        tok = _token_est(chars)
        hook_tokens += tok
        hook_items.append({"event": h.get("event"), "on_failure": h.get("on_failure"),
                           "estimated_tokens": tok})
    return {
        "ok": bool(rep.get("valid")),
        "valid": bool(rep.get("valid")),
        "command": "details",
        "name": rep.get("name"),
        "version": rep.get("version"),
        "path": rep.get("path"),
        "schema": rep.get("schema"),
        "description": desc,
        "description_tokens": desc_tokens,
        "tool_count": len(tools),
        "hook_count": len(hooks),
        "tools": tool_items,
        "hooks": hook_items,
        "breakdown": {"description": desc_tokens, "tools": tool_tokens, "hooks": hook_tokens},
        "estimated_tokens": desc_tokens + tool_tokens + hook_tokens,
        "estimation": "heuristic 4 chars ~ 1 token; excludes runtime tool schema overhead",
        "errors": list(rep.get("errors") or []),
        "warnings": list(rep.get("warnings") or []),
    }


def list_plugins(root):
    """Scan root/*/plugin.json and return a list of check_plugin() report dicts.

    Includes invalid plugins (valid=False, errors=[...]). Dirs without plugin.json
    are ignored (same as the live loader); symlink entries are reported invalid.
    Raises PluginError if root is missing, not a directory, or has too many entries.
    """
    if not isinstance(root, (str, os.PathLike)):
        raise PluginError("root must be a string")
    root_s = os.fspath(root)
    if not isinstance(root_s, str) or not root_s.strip():
        raise PluginError("root is empty")
    if len(root_s) > MAX_PATH_CHARS or "\x00" in root_s:
        raise PluginError("root path invalid")
    if not os.path.exists(root_s):
        raise PluginError("root not found: %s" % root_s[-120:])
    if not os.path.isdir(root_s):
        raise PluginError("root is not a directory: %s" % root_s[-120:])
    try:
        entries = sorted(os.scandir(root_s), key=lambda e: e.name)
    except OSError as exc:
        raise PluginError("cannot read root: %s" % (exc.strerror or "OS error")) from None
    if len(entries) > MAX_SCAN_ENTRIES:
        raise PluginError("root has too many entries (max %d)" % MAX_SCAN_ENTRIES)
    reports = []
    for entry in entries:
        path = os.path.join(root_s, entry.name)
        if os.path.islink(path):
            rep = _empty_report(path)
            rep["name"] = entry.name
            rep["errors"].append("symlink entries are not allowed")
            reports.append(rep)
            continue
        try:
            is_dir = entry.is_dir(follow_symlinks=False)
        except OSError:
            is_dir = False
        if not is_dir:
            continue
        manifest_path = os.path.join(path, MANIFEST_FILENAME)
        if not os.path.lexists(manifest_path):
            continue
        reports.append(check_plugin(path))
    return reports


def _safe_component(name):
    if not isinstance(name, str) or not name or name in (".", ".."):
        return False
    if "/" in name or "\\" in name or len(name) > 255:
        return False
    return not any(ord(ch) < 32 or ord(ch) == 127 for ch in name)


def _collect_source_tree(src_dir):
    """Validate source dir tree (no symlinks/specials/size overflow). Returns file list."""
    files = []
    total = 0
    entries_seen = 0
    try:
        for cur, dirs, names in os.walk(src_dir, followlinks=False):
            dirs.sort()
            names.sort()
            for d in dirs:
                full_d = os.path.join(cur, d)
                if not _safe_component(d):
                    raise PluginError("unsafe directory name %s" % _q(d))
                st = os.lstat(full_d)
                if stat.S_ISLNK(st.st_mode):
                    raise PluginError("symlink not allowed in plugin source: %s" % d)
                if not stat.S_ISDIR(st.st_mode):
                    raise PluginError("unexpected non-directory entry: %s" % d)
                entries_seen += 1
                if entries_seen > MAX_INSTALL_FILES * 2:
                    raise PluginError("plugin source has too many entries")
            for n in names:
                full_f = os.path.join(cur, n)
                if not _safe_component(n):
                    raise PluginError("unsafe file name %s" % _q(n))
                st = os.lstat(full_f)
                if stat.S_ISLNK(st.st_mode):
                    raise PluginError("symlink not allowed in plugin source: %s" % n)
                if not stat.S_ISREG(st.st_mode):
                    raise PluginError("special file not allowed in plugin source: %s" % n)
                rel = os.path.relpath(full_f, src_dir)
                if rel.startswith("..") or os.path.isabs(rel):
                    raise PluginError("plugin source path escapes source dir")
                if len(rel) > MAX_PATH_CHARS:
                    raise PluginError("plugin source path too long")
                if st.st_size > MAX_INSTALL_FILE_BYTES:
                    raise PluginError("file too large: %s (max %d bytes)" % (rel, MAX_INSTALL_FILE_BYTES))
                total += st.st_size
                if total > MAX_INSTALL_BYTES:
                    raise PluginError("plugin source too large (max %d bytes)" % MAX_INSTALL_BYTES)
                files.append((rel, full_f, st.st_size, stat.S_IMODE(st.st_mode) & 0o777))
                if len(files) > MAX_INSTALL_FILES:
                    raise PluginError("plugin source has too many files (max %d)" % MAX_INSTALL_FILES)
    except OSError as exc:
        raise PluginError("cannot read plugin source: %s" % (exc.strerror or "OS error")) from None
    return files, total


def _copy_file_nofollow(src, dst, expected_size):
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(src, flags)
    except OSError as exc:
        raise PluginError("cannot open source file: %s" % (exc.strerror or "OS error")) from None
    copied = 0
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise PluginError("source file is not regular")
        with os.fdopen(fd, "rb", closefd=True) as fin:
            fd = -1
            with open(dst, "xb") as fout:
                while True:
                    chunk = fin.read(65536)
                    if not chunk:
                        break
                    copied += len(chunk)
                    if copied > MAX_INSTALL_FILE_BYTES:
                        raise PluginError("file grew past size limit while copying")
                    fout.write(chunk)
    except OSError as exc:
        raise PluginError("copy failed: %s" % (exc.strerror or "OS error")) from None
    finally:
        if fd >= 0:
            os.close(fd)
    if copied != expected_size:
        raise PluginError("source file changed during copy")


def _fail(errors, **extra):
    out = {"ok": False, "errors": list(errors)}
    out.update(extra)
    return out


def _prepare_dest_root(dest_root):
    if not isinstance(dest_root, (str, os.PathLike)):
        raise PluginError("dest_root must be a string")
    root = os.fspath(dest_root)
    if not isinstance(root, str) or not root.strip():
        raise PluginError("dest_root is empty")
    if len(root) > MAX_PATH_CHARS or "\x00" in root:
        raise PluginError("dest_root invalid")
    if os.path.islink(root):
        raise PluginError("dest_root symlink not allowed")
    if os.path.lexists(root) and not os.path.isdir(root):
        raise PluginError("dest_root is not a directory")
    try:
        os.makedirs(root, mode=0o755, exist_ok=True)
    except OSError as exc:
        raise PluginError("cannot create dest_root: %s" % (exc.strerror or "OS error")) from None
    return os.path.abspath(root)


def install_plugin(src_dir, dest_root, force=False):
    """Copy a local plugin directory to <dest_root>/<manifest.name>/.

    Validates the source manifest, rejects symlinks/special files/oversize trees,
    refuses to overwrite unless force=True. Never executes plugin code.
    Returns a report dict {ok, name, dest, files, bytes, errors}.
    """
    try:
        if not isinstance(src_dir, (str, os.PathLike)):
            raise PluginError("src_dir must be a string")
        src = os.fspath(src_dir)
        if not isinstance(src, str) or not src.strip():
            raise PluginError("src_dir is empty")
        if len(src) > MAX_PATH_CHARS or "\x00" in src:
            raise PluginError("src_dir invalid")
        if os.path.islink(src):
            raise PluginError("symlink src_dir not allowed")
        if not os.path.exists(src):
            raise PluginError("src_dir not found")
        if not os.path.isdir(src):
            raise PluginError("src_dir is not a directory")
        files, total = _collect_source_tree(src)
        manifest_src = os.path.join(src, MANIFEST_FILENAME)
        if not any(rel == MANIFEST_FILENAME for rel, _f, _s, _m in files):
            raise PluginError("source has no %s" % MANIFEST_FILENAME)
        if os.path.islink(manifest_src):
            raise PluginError("symlink manifest not allowed")
        mf = load_manifest(manifest_src)
        canon, errors, warnings = canonical_manifest(mf, dirname=None)
        if errors:
            return _fail(errors, name=mf.get("name") if isinstance(mf.get("name"), str) else None)
        plugin_id = str(canon.get("name") or mf.get("name") or "")
        if not is_safe_plugin_id(plugin_id):
            raise PluginError("invalid plugin id")

        root = _prepare_dest_root(dest_root)
        dest = os.path.join(root, plugin_id)
        if os.path.lexists(dest):
            if os.path.islink(dest):
                raise PluginError("destination is a symlink; refusing")
            if not os.path.isdir(dest):
                raise PluginError("destination exists and is not a directory")
            if not force:
                raise PluginError("plugin '%s' already exists (use force to overwrite)" % plugin_id)

        stage = None
        backup = None
        try:
            stage = tempfile.mkdtemp(prefix=".gama-stage-", dir=root)
            os.chmod(stage, 0o755)
            for rel, full_f, size, mode in files:
                target = os.path.join(stage, rel)
                parent = os.path.dirname(target)
                if parent and not os.path.isdir(parent):
                    os.makedirs(parent, mode=0o755, exist_ok=True)
                _copy_file_nofollow(full_f, target, size)
                os.chmod(target, mode | 0o600)
            if os.path.lexists(dest):
                backup = tempfile.mkdtemp(prefix=".gama-old-", dir=root)
                os.rmdir(backup)
                os.rename(dest, backup)
                try:
                    os.rename(stage, dest)
                    stage = None
                except OSError:
                    if os.path.lexists(backup) and not os.path.lexists(dest):
                        os.rename(backup, dest)
                        backup = None
                    raise
                if backup and os.path.isdir(backup):
                    shutil.rmtree(backup, ignore_errors=True)
                    backup = None
            else:
                os.rename(stage, dest)
                stage = None
        except PluginError:
            raise
        except OSError as exc:
            raise PluginError("install failed: %s" % (exc.strerror or "OS error")) from None
        finally:
            if stage and os.path.isdir(stage):
                shutil.rmtree(stage, ignore_errors=True)
            if backup and os.path.isdir(backup) and os.path.isdir(dest):
                shutil.rmtree(backup, ignore_errors=True)

        return {
            "ok": True,
            "name": plugin_id,
            "id": plugin_id,
            "dest": dest,
            "files": len(files),
            "bytes": total,
            "errors": [],
        }
    except PluginError as exc:
        return _fail([str(exc)])


def remove_plugin(dest_root, plugin_id):
    """Delete <dest_root>/<plugin_id>/ only; rejects unsafe ids, symlinks and escapes."""
    try:
        if not isinstance(dest_root, (str, os.PathLike)):
            raise PluginError("dest_root must be a string")
        root = os.fspath(dest_root)
        if not isinstance(root, str) or not root.strip():
            raise PluginError("dest_root is empty")
        if len(root) > MAX_PATH_CHARS or "\x00" in root:
            raise PluginError("dest_root invalid")
        if not is_safe_plugin_id(plugin_id):
            raise PluginError("invalid plugin id %s" % _q(plugin_id))
        if os.path.islink(root):
            raise PluginError("dest_root symlink not allowed")
        if not os.path.exists(root) or not os.path.isdir(root):
            raise PluginError("dest_root not found or not a directory")
        root_real = os.path.realpath(root)
        target = os.path.join(root_real, plugin_id)
        if os.path.islink(target):
            raise PluginError("target is a symlink; refusing")
        if not os.path.lexists(target):
            raise PluginError("plugin '%s' not found" % plugin_id)
        if not os.path.isdir(target):
            raise PluginError("plugin '%s' is not a directory" % plugin_id)
        target_real = os.path.realpath(target)
        if os.path.dirname(target_real) != root_real or os.path.basename(target_real) != plugin_id:
            raise PluginError("refusing to remove path outside dest_root")
        try:
            shutil.rmtree(target)
        except OSError as exc:
            raise PluginError("remove failed: %s" % (exc.strerror or "OS error")) from None
        return {"ok": True, "name": plugin_id, "id": plugin_id, "removed": True,
                "path": target, "errors": []}
    except PluginError as exc:
        return _fail([str(exc)], name=plugin_id if isinstance(plugin_id, str) else None)


_EXAMPLE_RUN_PY = '''#!/usr/bin/env python3
"""Example GAMA plugin tool stub: stdin JSON arguments -> stdout JSON result."""
import json
import sys

PLUGIN = %s
TOOL = "echo"


def main():
    try:
        data = json.load(sys.stdin)
    except Exception as exc:
        print(json.dumps({"ok": False, "err": "invalid JSON on stdin: %%s" %% exc}))
        return 0
    if not isinstance(data, dict):
        print(json.dumps({"ok": False, "err": "expected a JSON object on stdin"}))
        return 0
    text = data.get("text", "")
    if not isinstance(text, str):
        print(json.dumps({"ok": False, "err": "text must be a string"}))
        return 0
    print(json.dumps({"ok": True, "plugin": PLUGIN, "tool": TOOL, "echo": text},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''


def create_example_plugin(dest_root, plugin_id, force=False):
    """Scaffold <dest_root>/<plugin_id>/ with plugin.json and a stdlib run.py stub.

    Returns a report dict {ok, name, id, dir, manifest_path, files, valid, errors}.
    """
    try:
        if not isinstance(dest_root, (str, os.PathLike)):
            raise PluginError("dest_root must be a string")
        root_in = os.fspath(dest_root)
        if not isinstance(root_in, str) or not root_in.strip():
            raise PluginError("dest_root is empty")
        if len(root_in) > MAX_PATH_CHARS or "\x00" in root_in:
            raise PluginError("dest_root invalid")
        if not is_safe_plugin_id(plugin_id):
            raise PluginError("invalid plugin id %s" % _q(plugin_id))
        if os.path.islink(root_in):
            raise PluginError("dest_root symlink not allowed")
        if os.path.lexists(root_in) and not os.path.isdir(root_in):
            raise PluginError("dest_root is not a directory")
        try:
            os.makedirs(root_in, mode=0o755, exist_ok=True)
        except OSError as exc:
            raise PluginError("cannot create dest_root: %s" % (exc.strerror or "OS error")) from None
        root = os.path.abspath(root_in)
        dest = os.path.join(root, plugin_id)
        if os.path.lexists(dest):
            if os.path.islink(dest):
                raise PluginError("destination is a symlink; refusing")
            if not force:
                raise PluginError("plugin '%s' already exists (use force to overwrite)" % plugin_id)
            if not os.path.isdir(dest):
                raise PluginError("destination exists and is not a directory")

        manifest = {
            "name": plugin_id,
            "version": "0.1.0",
            "apiVersion": API_VERSION,
            "description": "Example GAMA plugin '%s' generated by gama_plugin_sdk." % plugin_id,
            "tools": [
                {
                    "name": "echo",
                    "description": "Echo text from args. args: text (string).",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "text": {"type": "string", "description": "text to echo"},
                        },
                        "required": ["text"],
                        "additionalProperties": False,
                    },
                    "command": ["python3", "run.py"],
                    "timeout_s": 10,
                    "side_effect": "none",
                }
            ],
            "permissions": {"net": False, "fs_roots": []},
        }
        errors = validate_manifest(manifest, dirname=plugin_id)
        if errors:
            raise PluginError("; ".join(errors))

        stage = None
        backup = None
        try:
            stage = tempfile.mkdtemp(prefix=".gama-scaffold-", dir=root)
            os.chmod(stage, 0o755)
            with open(os.path.join(stage, MANIFEST_FILENAME), "w", encoding="utf-8") as fh:
                json.dump(manifest, fh, ensure_ascii=False, indent=2)
                fh.write("\n")
            os.chmod(os.path.join(stage, MANIFEST_FILENAME), 0o644)
            run_py = os.path.join(stage, "run.py")
            with open(run_py, "w", encoding="utf-8") as fh:
                fh.write(_EXAMPLE_RUN_PY % json.dumps(plugin_id))
            os.chmod(run_py, 0o755)
            if os.path.lexists(dest):
                backup = tempfile.mkdtemp(prefix=".gama-old-", dir=root)
                os.rmdir(backup)
                os.rename(dest, backup)
                try:
                    os.rename(stage, dest)
                    stage = None
                except OSError:
                    if os.path.lexists(backup) and not os.path.lexists(dest):
                        os.rename(backup, dest)
                        backup = None
                    raise
                if backup and os.path.isdir(backup):
                    shutil.rmtree(backup, ignore_errors=True)
                    backup = None
            else:
                os.rename(stage, dest)
                stage = None
        except OSError as exc:
            raise PluginError("scaffold failed: %s" % (exc.strerror or "OS error")) from None
        finally:
            if stage and os.path.isdir(stage):
                shutil.rmtree(stage, ignore_errors=True)
            if backup and os.path.isdir(backup) and os.path.isdir(dest):
                shutil.rmtree(backup, ignore_errors=True)

        rep = check_plugin(dest)
        return {
            "ok": bool(rep.get("valid")),
            "name": plugin_id,
            "id": plugin_id,
            "dir": dest,
            "path": dest,
            "manifest_path": os.path.join(dest, MANIFEST_FILENAME),
            "files": [MANIFEST_FILENAME, "run.py"],
            "valid": bool(rep.get("valid")),
            "errors": list(rep.get("errors") or []),
        }
    except PluginError as exc:
        return _fail([str(exc)], name=plugin_id if isinstance(plugin_id, str) else None)
