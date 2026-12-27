"""Declarative, fail-closed permission profiles (stdlib only)."""

import contextvars
import os
from pathlib import Path

_RANK = {False: 0, "ask": 1, True: 2}
_TOOLS = {"plan", "ask", "acceptEdits", "yolo", "default"}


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
        p = os.path.abspath(os.fspath(path))
        return any(os.path.commonpath((p, r)) == r for r in roots)
    except Exception:
        return False


def check_tool(profile, tool, args=None):
    name = str(tool or "").lower()
    args = args or {}
    if name in {str(x).lower() for x in profile.get("tool_deny", [])}:
        return {"effect": "deny", "reason": "tool_denied"}
    network_tool = any(x in name for x in ("web", "http", "ssh", "remote", "fetch", "browser"))
    if network_tool and not profile["network"]:
        return {"effect": "deny", "reason": "network_disabled"}
    fs_read = name in {"fs_read", "read_file", "file_read", "fs_glob", "fs_grep"} or name.startswith("fs_read")
    fs_write = name in {"fs_write", "fs_edit", "write_file", "file_write", "apply_patch", "fs_delete"}
    shell = name in {"shell", "run", "bash", "sh", "exec", "terminal", "command"}
    send = any(x in name for x in ("mail", "send", "message", "notify"))
    if fs_read or fs_write:
        path = args.get("path", args.get("file", args.get("target"))) if isinstance(args, dict) else None
        if path is not None and not _under(path, profile.get("fs_roots", [])):
            return {"effect": "deny", "reason": "path_outside_fs_roots"}
    key = "write" if fs_write else "shell" if shell else "send" if send else None
    if key:
        val = profile.get(key, False)
        return {"effect": "allow" if val is True else "ask" if val == "ask" else "deny", "reason": key + "_profile"}
    if name in {str(x).lower() for x in profile.get("tool_allow", [])}:
        return {"effect": "allow", "reason": "tool_allowed"}
    if fs_read:
        return {"effect": "allow", "reason": "read_only"}
    # Unknown/other tools: existing permission engine/rules handle them; profile only gates known categories.
    return {"effect": "allow", "reason": "not_profile_gated"}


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
