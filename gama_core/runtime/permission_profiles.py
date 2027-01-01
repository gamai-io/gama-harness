"""Declarative, fail-closed permission profiles (stdlib only)."""

import contextvars
import os
import re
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
_PATH_KEYS = ("path", "file", "target", "src", "dst", "source", "dest", "repo", "cwd", "workdir", "from", "to", "destination", "dest_dir", "output")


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


def workspace_roots(cwd=None, extra=None):
    """Return resolved workspace roots for the default acceptEdits write scope.

    Explicit cwd replaces the process cwd base; env roots (GAMA_WORKDIR,
    GAMA_PROJECT_DIR, GAMA_FS_EXTRA_ROOTS) and explicit extra roots are appended.
    """
    roots = []

    def _add(value):
        try:
            raw = os.fspath(value)
        except Exception:
            return
        if not isinstance(raw, str) or not raw.strip():
            return
        try:
            rp = os.path.realpath(os.path.abspath(os.path.expanduser(raw.strip())))
        except Exception:
            return
        if rp not in roots:
            roots.append(rp)

    _add(cwd if cwd is not None else os.getcwd())
    val = str(os.environ.get("GAMA_WORKDIR") or "").strip()
    if val:
        _add(val)
    val = str(os.environ.get("GAMA_PROJECT_DIR") or "").strip()
    if val:
        # Harness path allowlist treats GAMA_PROJECT_DIR as a colon-separated list.
        for part in val.split(":"):
            if part.strip():
                _add(part)
    raw_extra = str(os.environ.get("GAMA_FS_EXTRA_ROOTS") or "")
    if raw_extra:
        for part in raw_extra.split(os.pathsep):
            part = part.strip()
            if part:
                _add(part)
    if isinstance(extra, (list, tuple, set)):
        for item in extra:
            _add(item)
    return roots


_WRITE_ALIASES = {
    "write": "fs_write", "writefile": "fs_write", "write_file": "fs_write",
    "file_write": "fs_write", "edit": "fs_edit", "editfile": "fs_edit",
    "edit_file": "fs_edit", "replace": "fs_edit", "str_replace": "fs_edit",
    "multiedit": "fs_edit", "multi_edit": "fs_edit",
}

_WIN_ABS_RE = re.compile(r"^[A-Za-z]:[\\/]")


def _norm_scope_tool(name):
    n = str(name or "").strip().lower()
    try:
        from gama_permissions import _norm_tool as _nt
        n = (_nt(n) or n).strip().lower()
    except Exception:
        pass
    return _WRITE_ALIASES.get(n, n)


def write_paths_outside_workspace(profile, tool, args, cwd=None):
    """Return resolved write target paths outside the workspace roots (or [])."""
    name = str(tool or "").strip().lower()
    args = args if isinstance(args, dict) else {}
    # mcp_call / mcp__<target> wrappers delegate to a target tool.
    for _ in range(2):
        if name == "mcp_call":
            tgt = str(args.get("tool") or args.get("name") or "").strip().lower()
            sub = args
            for _k in ("args", "arguments"):
                if isinstance(args.get(_k), dict):
                    sub = args[_k]
                    break
            if not tgt:
                return []
            name, args = tgt, sub
        elif name.startswith("mcp__"):
            name = name.split("__", 1)[1].strip().lower()
        else:
            break
    name = _norm_scope_tool(name)
    if name not in _FS_WRITE_TOOLS or not isinstance(args, dict):
        return []

    proc_cwd = os.getcwd()

    def _abs_val(v):
        return os.path.abspath(os.path.expanduser(os.fspath(v)))

    try:
        if cwd is not None:
            base_abs = _abs_val(cwd)
        else:
            base_abs = _abs_val(args.get("cwd") or args.get("workdir") or proc_cwd)
    except Exception:
        base_abs = proc_cwd

    repo_abs = None
    repo_arg = args.get("repo")
    if isinstance(repo_arg, str) and repo_arg.strip():
        try:
            rv = os.path.expanduser(repo_arg.strip())
            if os.path.isabs(rv):
                repo_abs = os.path.abspath(rv)
            else:
                _repo_base = cwd if cwd is not None else (args.get("cwd") or args.get("workdir") or proc_cwd)
                repo_abs = os.path.abspath(os.path.join(_abs_val(_repo_base), rv))
        except Exception:
            repo_abs = None

    candidates = []  # (raw, base_dir or None -> base_abs)

    def _add_candidate(val, base=None):
        if isinstance(val, str) and val.strip():
            candidates.append((val.strip(), base_abs if base is None else base))
        elif isinstance(val, dict):
            for key in ("path", "file", "file_path", "filePath", "target"):
                if isinstance(val.get(key), str) and val[key].strip():
                    candidates.append((val[key].strip(), base_abs))
        elif isinstance(val, (list, tuple)):
            for x in val:
                if isinstance(x, dict):
                    for key in ("path", "file", "file_path", "filePath", "target"):
                        if isinstance(x.get(key), str) and x[key].strip():
                            candidates.append((x[key].strip(), base_abs))
                elif isinstance(x, str) and x.strip():
                    candidates.append((x.strip(), base_abs))

    for key in ("path", "file", "target", "src", "dst", "source", "dest",
                "file_path", "filePath", "src_path", "dst_path", "source_path", "dest_path",
                "out", "out_path", "output_path", "output", "filename",
                "from", "to", "destination", "dest_dir"):
        _add_candidate(args.get(key))
    for key in ("paths", "files"):
        _add_candidate(args.get(key))
    if repo_abs:
        candidates.append((repo_abs, proc_cwd))
    for key in ("cwd", "workdir"):
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            rv = os.path.expanduser(val.strip())
            if os.path.isabs(rv):
                candidates.append((os.path.abspath(rv), proc_cwd))
            else:
                _b = _abs_val(cwd) if cwd is not None else proc_cwd
                candidates.append((os.path.abspath(os.path.join(_b, rv)), proc_cwd))
    edits = args.get("edits")
    if isinstance(edits, list):
        for e in edits:
            if not isinstance(e, dict):
                continue
            for key in ("path", "file", "file_path", "filePath"):
                if isinstance(e.get(key), str) and e[key].strip():
                    candidates.append((e[key].strip(), base_abs))

    patch_base = repo_abs or base_abs

    def _add_patch_path(val):
        val = str(val or "").strip().strip('"')
        if not val or val == "/dev/null":
            return
        if val.startswith(("a/", "b/")):
            val = val[2:]
        if val:
            candidates.append((val, patch_base))

    for key in ("patch", "diff", "input"):
        txt = args.get(key)
        if not isinstance(txt, str):
            continue
        for line in txt.splitlines():
            if line.startswith("+++ ") or line.startswith("--- "):
                _add_patch_path(line[4:].split("\t", 1)[0].strip())
            elif line.startswith(("*** Add File:", "*** Update File:", "*** Delete File:", "*** Move to:")):
                _add_patch_path(line.split(":", 1)[1].strip())
            elif line.startswith("rename to ") or line.startswith("copy to "):
                _add_patch_path(line.split(" ", 2)[2].strip())
            elif line.startswith("diff --git "):
                parts = line.split()
                if len(parts) >= 4:
                    _add_patch_path(parts[2])
                    _add_patch_path(parts[3])

    extra = None
    if isinstance(profile, dict) and profile.get("fs_roots_enforced"):
        fsr = profile.get("fs_roots")
        if isinstance(fsr, list):
            extra = list(fsr)
    roots = workspace_roots(cwd=cwd, extra=extra)
    outside = []
    seen = set()
    for raw, base in candidates:
        raw = str(raw).strip()
        if not raw:
            continue
        try:
            raw = os.path.expanduser(raw)
            if raw.startswith("\\\\") or _WIN_ABS_RE.match(raw):
                rp = raw
            else:
                p = raw if os.path.isabs(raw) else os.path.join(base or base_abs, raw)
                rp = os.path.realpath(os.path.abspath(p))
        except Exception:
            continue
        if (raw.startswith("\\\\") or _WIN_ABS_RE.match(raw)) or not _under(rp, roots):
            if rp not in seen:
                outside.append(rp)
                seen.add(rp)
    return outside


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
