"""Declarative, fail-closed permission profiles (stdlib only)."""

import contextvars
import os
from pathlib import Path

_RANK = {False: 0, "ask": 1, True: 2}
_TOOLS = {"plan", "ask", "acceptEdits", "yolo", "default"}
_LEVEL_RANK = {"read_only": 0, "workspace": 1, "full": 2}
_FS_READ_TOOLS = {"fs_read", "read_file", "file_read", "fs_glob", "fs_grep", "read",
                  "grep", "glob", "list_dir", "fs_list", "fs_stat", "find"}
_FS_WRITE_TOOLS = {"fs_write", "fs_edit", "write_file", "file_write", "apply_patch",
                   "fs_delete", "fs_append", "fs_move", "fs_copy", "multi_file_edit",
                   "file_put", "edit", "write", "str_replace", "delete_file",
                   "file_delete", "file_move", "file_copy", "autofix", "office_edit",
                   "pptx_create", "make_doc", "make_pdf", "make_xlsx", "docs_gen",
                   "git_push", "git_pr", "sql_write", "upload"}
_SHELL_TOOLS = {"shell", "run", "bash", "sh", "exec", "terminal", "command",
                "run_program", "sandbox_shell", "sandbox_run", "gama_script", "pty", "process",
                "python_exec", "python_run", "pythonrun", "codeexec", "code_exec",
                "db_exec", "sql_exec", "docker", "kubectl", "podman"}
_SEND_TOOLS = {"mail", "wa_send", "wa_send_file", "send_file", "ponuda", "notify",
               "inbox_send", "email_send", "telegram_send", "share"}
_NETWORK_TOOLS = {"web", "web_search", "web_fetch", "browser", "cdp", "sbrowse",
                  "ssh", "scp", "remote", "fetch", "http", "http_get", "http_post",
                  "curl", "wget", "browser_use", "computer_use"}
_NETWORK_PREFIXES = ("web_", "http_", "remote_", "browser_", "mcp__")
_PATH_KEYS = ("path", "file", "target", "src", "dst", "source", "dest", "repo", "cwd", "workdir")


def _root_list(value):
    if value is None:
        return [os.path.abspath(os.getcwd())]
    if not isinstance(value, list):
        raise ValueError("fs_roots must be a list")
    out = []
    for item in value:
        p = os.path.abspath(os.fspath(item))
        if ".." in Path(os.fspath(item)).parts:
            raise ValueError("fs_roots cannot contain ..")
        if p not in out:
            out.append(p)
    return out


PROFILES = {
    "plan": {"network": False, "write": False, "shell": False, "send": False, "sandbox_level": "read_only"},
    "ask": {"network": False, "write": "ask", "shell": "ask", "send": "ask", "sandbox_level": "read_only"},
    "acceptEdits": {"network": False, "write": True, "shell": "ask", "send": "ask", "sandbox_level": "workspace"},
    "yolo": {"network": True, "write": True, "shell": True, "send": True, "sandbox_level": "full"},
    "default": {"network": False, "write": "ask", "shell": "ask", "send": "ask", "sandbox_level": "read_only"},
}


def get_profile(mode="default", overrides=None):
    mode = str(mode or "default")
    if mode not in PROFILES:
        raise ValueError("unknown permission mode")
    base = dict(PROFILES[mode])
    ov = {} if overrides is None else overrides
    if not isinstance(ov, dict):
        raise ValueError("overrides must be a dict")
    unknown = set(ov) - {"fs_roots", "network", "write", "shell", "send", "timeout_s", "tool_allow", "tool_deny", "sandbox_level", "permission_mode"}
    if unknown:
        raise ValueError("unknown override: " + sorted(unknown)[0])
    base.update(ov)
    if not isinstance(base.get("network"), bool):
        raise ValueError("network must be bool")
    for key in ("write", "shell", "send"):
        if base[key] not in (True, False, "ask"):
            raise ValueError(key + " must be bool or ask")
    timeout = base.get("timeout_s", 60)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 5 <= timeout <= 3600:
        raise ValueError("timeout_s outside 5..3600")
    level = base.get("sandbox_level", "read_only")
    if level not in ("read_only", "workspace", "full"):
        raise ValueError("invalid sandbox_level")
    allow = base.get("tool_allow", [])
    deny = base.get("tool_deny", [])
    if not isinstance(allow, list) or not isinstance(deny, list) or not all(isinstance(x, str) for x in allow + deny):
        raise ValueError("tool lists must contain strings")
    return {"fs_roots": _root_list(base.get("fs_roots")), "network": base["network"],
            "write": base["write"], "shell": base["shell"], "send": base["send"],
            "timeout_s": timeout, "tool_allow": list(dict.fromkeys(allow)),
            "tool_deny": list(dict.fromkeys(deny)), "sandbox_level": level,
            "permission_mode": mode, "source": "profile:" + mode,
            "fs_roots_enforced": bool(isinstance(ov, dict) and "fs_roots" in ov)}


def _under(path, roots):
    try:
        p = os.path.realpath(os.path.abspath(os.fspath(path)))
        for r in roots:
            rr = os.path.realpath(os.path.abspath(os.fspath(r)))
            try:
                if os.path.commonpath((p, rr)) == rr:
                    return True
            except Exception:
                continue
        return False
    except Exception:
        return False


def _arg_paths(args):
    out = []
    if not isinstance(args, dict):
        return out
    for key in _PATH_KEYS:
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            out.append(val)
        elif isinstance(val, (list, tuple)):
            out.extend(str(x) for x in val[:50] if isinstance(x, str) and x.strip())
    for key in ("paths", "files"):
        val = args.get(key)
        if isinstance(val, (list, tuple)):
            out.extend(str(x) for x in val[:50] if isinstance(x, str) and x.strip())
    return out


def _check_tool_core(profile, tool, args=None, _depth=0):
    name = str(tool or "").lower()
    args = args if isinstance(args, dict) else {}
    deny = {str(x).lower() for x in profile.get("tool_deny", [])}
    if name in deny:
        return {"effect": "deny", "reason": "tool_denied"}
    if name.startswith("plugin__"):
        pval = profile.get("write", False)
        return {"effect": "allow" if pval is True else "ask" if pval == "ask" else "deny",
                "reason": "plugin_tool_write"}
    if name.startswith("mcp__") and _depth >= 2:
        return {"effect": "deny", "reason": "mcp_target_unknown"}
    if name == "mcp_call" or name.startswith("mcp__"):
        tgt = ""
        sub = args
        if name == "mcp_call":
            tgt = str(args.get("tool") or args.get("name") or "").strip()
            for _k in ("args", "arguments"):
                if isinstance(args.get(_k), dict):
                    sub = args.get(_k); break
        else:
            tgt = name.split("__", 1)[1].strip()
        if not tgt or tgt.lower() in ("mcp_call", "mcp__") or _depth >= 2:
            return {"effect": "deny", "reason": "mcp_target_invalid"}
        _res = _check_tool_core(profile, tgt, sub, _depth + 1)
        if _res.get("reason") == "not_profile_gated":
            if str(profile.get("permission_mode") or "") in ("yolo", "default"):
                return {"effect": "ask", "reason": "mcp_target_unknown"}
            return {"effect": "deny", "reason": "mcp_target_unknown"}
        return _res
    network_tool = name in _NETWORK_TOOLS or name.startswith(_NETWORK_PREFIXES)
    if network_tool and not profile["network"]:
        eff = "deny" if profile.get("permission_mode") == "plan" else "ask"
        return {"effect": eff, "reason": "network_disabled"}
    if name in _FS_READ_TOOLS or name in _FS_WRITE_TOOLS:
        for path in _arg_paths(args):
            if not _under(path, profile.get("fs_roots", [])):
                return {"effect": "deny", "reason": "path_outside_fs_roots"}
    key = None
    if name in _FS_WRITE_TOOLS:
        key = "write"
    elif name in _SHELL_TOOLS:
        key = "shell"
    elif name in _SEND_TOOLS:
        key = "send"
    elif name == "git" and str(args.get("action") or "").lower() in (
            "add", "commit", "checkout", "restore", "revert", "apply", "stash", "branch",
            "push", "reset", "clean", "merge", "rebase", "rm", "pull", "tag", "cherry-pick", "switch"):
        key = "write"
    elif name == "mcp_call" or name.startswith("mcp__"):
        key = None
    if key:
        val = profile.get(key, False)
        return {"effect": "allow" if val is True else "ask" if val == "ask" else "deny",
                "reason": key + "_profile"}
    if name in _FS_READ_TOOLS:
        return {"effect": "allow", "reason": "read_only"}
    if name in {str(x).lower() for x in profile.get("tool_allow", [])}:
        return {"effect": "allow", "reason": "tool_allowed"}
    return {"effect": "allow", "reason": "not_profile_gated"}


def check_tool(profile, tool, args=None, _depth=0):
    """Permission profile check + optional opt-in guardian preflight (GAMA_GUARDIAN=1).

    Guardian can only tighten the base decision; errors fail closed to deny.
    """
    res = _check_tool_core(profile, tool, args, _depth)
    try:
        if str(os.environ.get("GAMA_GUARDIAN", "0") or "").strip().lower() not in ("1", "true", "on", "yes"):
            return res
        import gama_guardian as _gd
        gr = _gd.evaluate(tool, args if isinstance(args, dict) else {},
                          base_decision=str((res or {}).get("effect") or "deny"),
                          profile=profile, audit=True)
        out = dict(res or {})
        gd_effect = str(gr.get("decision") or "deny")
        if gd_effect != out.get("effect"):
            out["effect"] = gd_effect
            out["reason"] = "guardian:" + str(gr.get("reason") or out.get("reason") or "")
        out["guardian"] = {k: gr.get(k) for k in (
            "decision", "guardian_decision", "reason", "rules", "audit_id", "read_only", "version")}
        return out
    except Exception as e:
        return {"effect": "deny", "reason": "guardian_error", "error": str(e)[:120]}


def child_profile(parent, kind="subagent", overrides=None):
    if kind not in ("subagent", "plugin"):
        raise ValueError("invalid child kind")
    requested = get_profile(parent.get("permission_mode", "default"), overrides)
    if not overrides or "fs_roots" not in overrides:
        requested["fs_roots"] = list(parent["fs_roots"])
    roots = []
    for a in parent["fs_roots"]:
        for b in requested["fs_roots"]:
            if _under(b, [a]): roots.append(b)
            elif _under(a, [b]): roots.append(a)
    child = dict(requested)
    child["fs_roots"] = list(dict.fromkeys(roots))
    child["network"] = bool(parent["network"] and requested["network"] and kind != "plugin")
    for key in ("write", "shell", "send"):
        child[key] = (key if False else [False, "ask", True][min(_RANK[parent[key]], _RANK[requested[key]])])
    child["tool_deny"] = list(dict.fromkeys(parent.get("tool_deny", []) + child.get("tool_deny", [])))
    child["fs_roots_enforced"] = bool(parent.get("fs_roots_enforced") or requested.get("fs_roots_enforced"))
    # No escalation: child sandbox level/timeout cannot exceed parent; tool allow lists intersect.
    _pl = parent.get("sandbox_level", "read_only")
    _cl = child.get("sandbox_level", "read_only")
    child["sandbox_level"] = _pl if _LEVEL_RANK.get(_pl, 0) <= _LEVEL_RANK.get(_cl, 0) else _cl
    try:
        child["timeout_s"] = min(float(parent.get("timeout_s", 60)), float(child.get("timeout_s", 60)))
    except Exception:
        child["timeout_s"] = 60
    _pallow = list(parent.get("tool_allow") or [])
    if _pallow:
        _req = list(child.get("tool_allow") or [])
        _int = [x for x in (_req if _req else _pallow) if x in set(_pallow)]
        child["tool_allow"] = list(dict.fromkeys(_int))
    child["source"] = "child:" + kind
    return child


def to_env(profile):
    env = {"GAMA_PERMISSION_MODE": str(profile["permission_mode"]), "GAMA_SANDBOX_LEVEL": str(profile["sandbox_level"])}
    if profile.get("fs_roots"):
        env["GAMA_FS_ROOTS"] = os.pathsep.join(profile["fs_roots"])
    return env


# Active profile context (propagated explicitly to worker threads by the harness).
_ACTIVE_PROFILE = contextvars.ContextVar("gama_active_permission_profile", default=None)


def set_active_profile(profile):
    """Bind the active permission profile in the current context; returns a reset token."""
    val = dict(profile) if isinstance(profile, dict) else None
    return _ACTIVE_PROFILE.set(val)


def reset_active_profile(token):
    try:
        _ACTIVE_PROFILE.reset(token)
    except Exception:
        pass


def get_active_profile():
    val = _ACTIVE_PROFILE.get()
    return dict(val) if isinstance(val, dict) else None


class profile_context:
    """Context manager: with profile_context(profile): ... (resets on exit)."""

    def __init__(self, profile):
        self.profile = profile
        self.token = None

    def __enter__(self):
        self.token = set_active_profile(self.profile)
        return self.profile

    def __exit__(self, *a):
        reset_active_profile(self.token)
        return False
